"""Fetch one immutable RECORDED table. Publish only verified bytes."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from world import recorded_dice as dice

REV = "18629fc3fb20d3460de2e497418e39d299c818d0"
ROOT = f"https://raw.githubusercontent.com/NavisWORLD/The-beast-box-/{REV}/evidence/zeref-qrec-002/"
PROOF = Path(__file__).with_name("zeref_recorded_table.json")
PROOF_SHA = "b726ffa782fea022d49b9b7cfb00e1660db7da9921542572d578e9a2305fb32a"
BACKOFF = (1, 2, 4)
RETRY_HTTP = {408, 429, 500, 502, 503, 504}


def verify_origin(raw):
    if hashlib.sha256(raw).hexdigest() != PROOF_SHA:
        raise ValueError("RECORDED provenance mismatch")
    meta = json.loads(raw)
    a, t, shots = meta["archive"], meta["table"], meta["shots_by_class"]
    if (meta["schema"], meta["label"], a["repo"], a["rev"], a["file"], a["file_sha256"],
            t["bits"], t["bytes"], t["sha256"], shots["total_in_table"]) != (
            dice.TABLE_SCHEMA, dice.TABLE_LABEL, dice.ARCHIVE_REPO, dice.ARCHIVE_REV,
            dice.ARCHIVE_FILE, dice.ARCHIVE_FILE_SHA256, dice.TABLE_BITS, dice.TABLE_BYTES,
            dice.TABLE_SHA256, dice.TABLE_BITS):
        raise ValueError("wrong RECORDED archive or table")
    return meta


def transient(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in RETRY_HTTP
    if isinstance(exc, urllib.error.URLError):
        exc = exc.reason
    return (isinstance(exc, (TimeoutError, ConnectionResetError, ConnectionAbortedError,
                             ConnectionRefusedError, http.client.IncompleteRead))
            or isinstance(exc, socket.gaierror) and exc.errno == socket.EAI_AGAIN)


def fetch(target, *, opener=urllib.request.urlopen, sleep=time.sleep, proof=PROOF):
    meta = verify_origin(proof.read_bytes())
    url = ROOT + meta["table"]["file"]
    target = Path(target)
    for attempt in range(len(BACKOFF) + 1):
        try:
            with opener(url, timeout=30) as response:
                if response.geturl() != url or response.status != 200:
                    raise ValueError("unexpected RECORDED source or response")
                data = response.read(dice.TABLE_BYTES + 1)
            break
        except (OSError, http.client.IncompleteRead) as exc:
            if attempt >= len(BACKOFF) or not transient(exc):
                raise
            print(f"Transient RECORDED transport error {type(exc).__name__}, retry {attempt + 1}")
            sleep(BACKOFF[attempt])
    if len(data) != dice.TABLE_BYTES or hashlib.sha256(data).hexdigest() != dice.TABLE_SHA256:
        raise ValueError("RECORDED table size or SHA-256 mismatch")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(data)
            out.close()
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)
    return {"label": dice.DICE_LABEL, "revision": REV, "proof_sha256": PROOF_SHA,
            "archive": meta["archive"], "shots": meta["shots_by_class"],
            "table_sha256": dice.TABLE_SHA256, "attempts": attempt + 1}


if __name__ == "__main__":
    print(json.dumps(fetch(sys.argv[1]), sort_keys=True))
