"""Explicit archive profile provenance and repeated update rejection."""
from types import SimpleNamespace

import pytest

from scripts import zeref_archive_training_profile as profile

PIN = "c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00"


def test_profile_requires_explicit_opt_in():
    with pytest.raises(ValueError,match="explicit experimental"):
        profile.ArchiveTickProfile(None,PIN,"normal","correct")
    with pytest.raises(ValueError,match="unreviewed source"):
        profile.ArchiveTickProfile(None,"0"*64,profile.PROFILE,"correct")


def test_profile_verifies_each_chunk_and_rejects_duplicate(monkeypatch):
    count=0
    def stream(_):
        nonlocal count
        count+=1
        yield b"original" if count == 1 else b"modified"
    monkeypatch.setattr(profile,"chunks",stream)
    hook=profile.ArchiveTickProfile(None,PIN,profile.PROFILE,"correct")
    posts=SimpleNamespace(shape=(8,256))
    with pytest.raises(ValueError,match="duplicate"):
        hook.apply(None,posts,accepted_step=0)
    with pytest.raises(ValueError,match="changed after preflight"):
        hook.apply(None,posts,accepted_step=1)
    assert hook.step == hook.processed == 0
