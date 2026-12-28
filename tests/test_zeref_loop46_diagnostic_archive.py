from pathlib import Path
from scripts.zeref_loop46_diagnostic_archive_audit import audit


def test_native_diagnostic_archives_have_complete_immutable_journals():
    root=Path(__file__).resolve().parents[1]/'evidence'
    receipts=audit(root)
    assert len(receipts)==6
    assert all(r['rows']>0 and r['dropped']==0 for r in receipts.values())
