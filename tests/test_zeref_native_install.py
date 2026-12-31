"""No network or actual pickle data in installer contract tests."""
import hashlib
import io
import json
import tarfile

import pytest

from models.rawrphos.inference import public_pin as p


def fixture_archive(tmp_path, extra=None):
    content = {name: name.encode() for name in p.FILES}
    sha = hashlib.sha256(content['model.safetensors']).hexdigest()
    content['metadata.json'] = json.dumps(dict(model_id='rawrphos-native', lineage='native-from-scratch',
                                                     checkpoint_sha256=sha, training_steps=123)).encode()
    content['manifest.json'] = json.dumps({'schema': 'rawrphos-checkpoint-v1',
                                         'files': {k: hashlib.sha256(v).hexdigest() for k, v in content.items()}}).encode()
    archive = tmp_path / 'release.tar.gz'
    with tarfile.open(archive, 'w:gz') as tf:
        for k, data in content.items():
            member = tarfile.TarInfo('accepted-checkpoint/' + k)
            member.size = len(data)
            tf.addfile(member, io.BytesIO(data))
        if extra:
            tf.addfile(extra)
    tag = 'zeref-006-cycle-1-' + sha[:12]
    pin = dict(schema='rawrphos-public-pin-v1', model_id='rawrphos-native', training_steps=123,
               checkpoint_sha256=sha, promotion=dict(release_tag=tag, release_asset_sha256=p.digest_file(archive),
                   promote=True, candidate_sha256=sha, promotion_decision={'technical_integrity': True}))
    return archive, pin


def test_install_reuse_and_corruption(tmp_path):
    archive, raw = fixture_archive(tmp_path)
    pin = p.parse_pin(raw)
    calls = []
    def downloader(_pin, target):
        calls.append(1)
        target.write_bytes(archive.read_bytes())
    home = tmp_path / 'home'
    assert p.install(home, pin_loader=lambda: pin, downloader=downloader) == pin
    assert p.install(home, pin_loader=lambda: pin, downloader=downloader) == pin
    assert len(calls) == 1
    saved, path = p.local_pin(home)
    assert saved == pin and path.name == pin['sha']
    (path / 'model.safetensors').write_bytes(b'wrong')
    with pytest.raises(ValueError, match='checkpoint hash mismatch'):
        p.install(home, pin_loader=lambda: pin, downloader=downloader)
    assert json.loads((home / 'active.json').read_text()) == pin


@pytest.mark.parametrize('kind', ['traversal','symlink','hardlink','duplicate'])
def test_reject_archive(tmp_path, kind):
    member = tarfile.TarInfo('../escape' if kind == 'traversal' else 'accepted-checkpoint/model.safetensors' if kind == 'duplicate' else 'link')
    if kind in ('symlink','hardlink'):
        member.type = tarfile.SYMTYPE if kind == 'symlink' else tarfile.LNKTYPE
        member.linkname = '../escape'
    archive, raw = fixture_archive(tmp_path, member)
    pin = p.parse_pin(raw)
    home = tmp_path / 'home'
    with pytest.raises(ValueError, match='unsafe or duplicate'):
        p.install(home, pin_loader=lambda: pin, downloader=lambda _, dest: dest.write_bytes(archive.read_bytes()))
    assert not (home / 'active.json').exists()
    assert not (home / pin['sha']).exists()


def test_reject_unapproved_and_tampered(tmp_path):
    archive, raw = fixture_archive(tmp_path)
    pin = p.parse_pin(raw)
    raw['promotion']['promotion_decision']['technical_integrity'] = False
    with pytest.raises(ValueError, match='unapproved'):
        p.parse_pin(raw)
    home = tmp_path / 'home'
    with pytest.raises(ValueError, match='archive hash'):
        p.install(home, pin_loader=lambda: pin, downloader=lambda _, dest: dest.write_bytes(b'bad'))
    assert not (home / 'active.json').exists()
