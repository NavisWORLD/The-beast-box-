"""Explicit, hash-pinned installation of Zeref's native public checkpoint.

No provider key, inference network, training, or executable archive content.
Only install contacts GitHub; normal prompts use the locally selected pin.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse
from urllib.request import urlopen

PIN_URL = ('https://raw.githubusercontent.com/NavisWORLD/The-beast-box-/main/'
           'apps/beastbox-cloud/lib/rawrphos-public-pin.json')
RELEASE_ROOT = 'https://github.com/NavisWORLD/The-beast-box-/releases/download/'
LIMIT = 4 * 1024**3
PIN_LIMIT = 2 * 1024**2
DIGEST = re.compile(r'[0-9a-f]{64}')
TAG = re.compile(r'zeref-006-cycle-[1-9][0-9]*-([0-9a-f]{12})')
FILES = {'model.safetensors', 'config.json', 'metadata.json', 'training_state.pt',
         'tokenizer/tokenizer.json', 'tokenizer/metadata.json'}


def digest_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(part)
    return digest.hexdigest()


def parse_pin(pin):
    if pin.get('schema') != 'rawrphos-public-pin-v1' or pin.get('model_id') != 'rawrphos-native':
        raise ValueError('wrong public pin identity')
    step, sha = pin.get('training_steps'), pin.get('checkpoint_sha256')
    p = pin.get('promotion') or {}
    tag, asset = p.get('release_tag'), p.get('release_asset_sha256')
    match = TAG.fullmatch(str(tag))
    if (type(step) is not int or step < 1 or not DIGEST.fullmatch(str(sha))
            or not match or match.group(1) != sha[:12] or not DIGEST.fullmatch(str(asset))
            or p.get('promote') is not True or p.get('candidate_sha256') != sha
            or (p.get('promotion_decision') or {}).get('technical_integrity') is not True):
        raise ValueError('unapproved or malformed public pin')
    return dict(step=step, sha=sha, tag=tag, asset=asset)


def open_https(url):
    response = urlopen(url, timeout=60)
    parsed = urlparse(response.geturl())
    if parsed.scheme != 'https' or parsed.hostname not in {
        'raw.githubusercontent.com', 'github.com', 'release-assets.githubusercontent.com',
        'objects.githubusercontent.com', 'github-releases.githubusercontent.com',
    }:
        response.close()
        raise ValueError('unexpected public release redirect')
    return response


def get_pin():
    with open_https(PIN_URL) as response:
        data = response.read(PIN_LIMIT + 1)
    if len(data) > PIN_LIMIT:
        raise ValueError('public pin exceeds byte limit')
    return parse_pin(json.loads(data))


def download(pin, target):
    h, size = hashlib.sha256(), 0
    tag = pin['tag']
    with open_https(f'{RELEASE_ROOT}{tag}/{tag}.tar.gz') as source, target.open('xb') as dst:
        for part in iter(lambda: source.read(1024 * 1024), b''):
            size += len(part)
            if size > LIMIT:
                raise ValueError('release exceeds local install size limit')
            h.update(part)
            dst.write(part)
    if h.hexdigest() != pin['asset']:
        raise ValueError('release archive hash mismatch')


def extract_checkpoint(archive, destination):
    """Extract only the exact native bundle. No links, writes outside staging, or pickle load."""
    expected = {'accepted-checkpoint/' + x for x in FILES | {'manifest.json'}}
    found, seen = set(), set()
    total = 0
    destination.mkdir()
    with tarfile.open(archive, 'r:gz') as tf:
        for member in tf:
            path = PurePosixPath(member.name)
            name = path.as_posix()
            if (path.is_absolute() or '..' in path.parts or '\\' in name
                    or name in seen or not (member.isfile() or member.isdir())):
                raise ValueError('unsafe or duplicate release member')
            seen.add(name)
            if member.isdir():
                continue
            total += member.size
            if total > LIMIT:
                raise ValueError('expanded release exceeds local install size limit')
            if name not in expected:
                continue
            target = destination / name.removeprefix('accepted-checkpoint/')
            target.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(member) as source, target.open('xb') as dst:
                shutil.copyfileobj(source, dst, 1024 * 1024)
            found.add(name)
    if found != expected:
        raise ValueError('incomplete native checkpoint')


def verify_checkpoint(path, pin):
    if path.is_symlink():
        raise ValueError('refusing linked checkpoint')
    manifest = json.loads((path / 'manifest.json').read_text())
    expected = manifest.get('files', {})
    if manifest.get('schema') != 'rawrphos-checkpoint-v1' or set(expected) != FILES:
        raise ValueError('invalid checkpoint manifest')
    for name, digest in expected.items():
        file = path / name
        if file.is_symlink() or file.parent.is_symlink() or not DIGEST.fullmatch(str(digest)) or digest_file(file) != digest:
            raise ValueError(f'checkpoint hash mismatch: {name}')
    meta = json.loads((path / 'metadata.json').read_text())
    if (expected['model.safetensors'] != pin['sha'] or meta.get('checkpoint_sha256') != pin['sha']
            or meta.get('training_steps') != pin['step'] or meta.get('lineage') != 'native-from-scratch'
            or meta.get('model_id') != 'rawrphos-native'):
        raise ValueError('checkpoint does not match public pin')
    return meta


def install(home, *, pin_loader=get_pin, downloader=download):
    pin = pin_loader()
    home.mkdir(parents=True, exist_ok=True)
    target = home / pin['sha']
    if not target.exists():
        with tempfile.TemporaryDirectory(prefix='.stage-', dir=home) as tmp:
            stage = Path(tmp)
            archive, candidate = stage / 'release.tar.gz', stage / 'checkpoint'
            downloader(pin, archive)
            if digest_file(archive) != pin['asset']:
                raise ValueError('release archive hash mismatch')
            extract_checkpoint(archive, candidate)
            verify_checkpoint(candidate, pin)
            candidate.rename(target)
    verify_checkpoint(target, pin)
    with tempfile.NamedTemporaryFile(mode='w', dir=home, prefix='.pin-', delete=False) as f:
        json.dump(pin, f)
        marker = Path(f.name)
    os.replace(marker, home / 'active.json')
    return pin


def local_pin(home):
    pin = json.loads((home / 'active.json').read_text())
    if not DIGEST.fullmatch(str(pin.get('sha'))) or type(pin.get('step')) is not int:
        raise ValueError('invalid local pin marker')
    path = home / pin['sha']
    return pin, path


def main(argv=None):
    parser = argparse.ArgumentParser(description='Install and run the real pinned Zeref RAWRPHØS model, locally.')
    parser.add_argument('--home', type=Path, default=Path.home() / '.beastbox' / 'native')
    parser.add_argument('--threads', type=int, default=4)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('install', help='Explicitly download/verify current approved public pin; preserve prior pins')
    sub.add_parser('info', help='Load and verify actual local native tensors and print identity')
    prompt = sub.add_parser('prompt', help='Generate locally, without teacher, tools, or remote calls')
    prompt.add_argument('text')
    prompt.add_argument('--max-tokens', type=int, default=32)
    prompt.add_argument('--seed', type=int, default=67)
    args = parser.parse_args(argv)
    if not 1 <= args.threads <= 32:
        parser.error('threads must be 1..32')
    try:
        if args.command == 'install':
            print(json.dumps(install(args.home), indent=2))
            return 0
        pin, path = local_pin(args.home)
        verify_checkpoint(path, pin)
        try:
            from rawrphos.inference.engine import Engine
        except ModuleNotFoundError as exc:
            raise RuntimeError('Install cosmos-beast-box with the [ml] extra for native inference') from exc
        model = Engine(path, expected_sha256=pin['sha'], max_new_tokens=256, threads=args.threads)
        if args.command == 'info':
            print(json.dumps(model.info(), indent=2))
        else:
            if not 1 <= args.max_tokens <= 256 or not 0 <= args.seed < 2**63:
                raise ValueError('invalid generation budget or seed')
            print(model.complete(args.text, max_tokens=args.max_tokens, temperature=0, seed=args.seed))
            print(json.dumps(model.last_metrics), file=sys.stderr)
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f'zeref-native: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
