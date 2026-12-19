import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_appetite_loop as Appetite
import zeref_select_study_event as Selector
import zeref_self_study_training as Training
from zeref_license_registry import (
    APPETITE_ACCEPTED_LICENSES,
    STUDY_LICENSES,
    is_approved_study_origin,
    is_approved_study_source,
)


ANSWER = "The academy is an institution of tertiary education."
QUESTION = "What is the academy?"


def _ledger_entry(source_name, url, license_name):
    row = {
        "assistant": ANSWER,
        "label": "TAUGHT",
        "license": license_name,
        "mode": "chat",
        "origin": url,
        "source": "zeref-self-study-taught",
        "user": QUESTION,
    }
    return {
        "status": "studied",
        "question": QUESTION,
        "topic": "academy",
        "source_url": url,
        "source": source_name,
        "license": license_name,
        "taught_row": row,
    }


def _training_row(url, license_name):
    return {
        "user": QUESTION,
        "assistant": ANSWER,
        "label": "TAUGHT",
        "license": license_name,
        "origin": url,
        "source": "zeref-self-study-taught",
    }


def _appetite_event(source_name, url, license_name):
    return {
        "question": QUESTION,
        "narration": ANSWER,
        "source": url,
        "source_label": source_name,
        "license": license_name,
        "topic": "academy",
    }


def test_all_self_study_gates_accept_the_same_registered_source_pairs():
    cases = [
        ("Wikipedia", "https://en.wikipedia.org/wiki/Academy", "CC-BY-SA-4.0"),
        ("DuckDuckGo instant answer (Wikipedia abstract)", "https://en.wikipedia.org/wiki/Academy", "CC-BY-SA-4.0"),
        ("Wikidata", "https://www.wikidata.org/wiki/Q123", "CC0-1.0"),
    ]
    assert STUDY_LICENSES == {"CC-BY-SA-4.0", "CC0-1.0"}
    assert APPETITE_ACCEPTED_LICENSES == STUDY_LICENSES | {"PUBLIC-DOMAIN", "original"}
    for source_name, url, license_name in cases:
        assert is_approved_study_source(source_name, url, license_name)
        assert is_approved_study_origin(url, license_name)
        assert Selector._valid_taught_entry(_ledger_entry(source_name, url, license_name))
        assert Training.validate_self_study_row(_training_row(url, license_name))
        assert Appetite.validate_study_event(_appetite_event(source_name, url, license_name))["license"] == license_name


def test_all_self_study_gates_reject_unregistered_origin_license_pairs():
    cases = [
        ("Wikipedia", "http://en.wikipedia.org/wiki/Academy", "CC-BY-SA-4.0"),
        ("Wikipedia", "https://example.com/wiki/Academy", "CC-BY-SA-4.0"),
        ("Wikipedia", "https://en.wikipedia.org/wiki/Academy", "CC0-1.0"),
        ("Wikidata", "https://www.wikidata.org/wiki/Q0", "CC0-1.0"),
        ("Wikidata", "https://www.wikidata.org/wiki/Q123", "CC-BY-SA-4.0"),
        ("Wikidata", "https://user@www.wikidata.org/wiki/Q123", "CC0-1.0"),
    ]
    for source_name, url, license_name in cases:
        assert not is_approved_study_source(source_name, url, license_name)
        assert not is_approved_study_origin(url, license_name)
        assert not Selector._valid_taught_entry(_ledger_entry(source_name, url, license_name))
        assert not Training.validate_self_study_row(_training_row(url, license_name))
        try:
            Appetite.validate_study_event(_appetite_event(source_name, url, license_name))
        except ValueError:
            pass
        else:
            raise AssertionError("Appetite admitted an unregistered study source")


def test_source_label_must_match_registered_domain():
    assert not is_approved_study_source("Wikipedia", "https://www.wikidata.org/wiki/Q123", "CC0-1.0")
    assert not Selector._valid_taught_entry(_ledger_entry("Wikipedia", "https://www.wikidata.org/wiki/Q123", "CC0-1.0"))
    try:
        Appetite.validate_study_event(_appetite_event("Wikipedia", "https://www.wikidata.org/wiki/Q123", "CC0-1.0"))
    except ValueError:
        pass
    else:
        raise AssertionError("Appetite accepted a mismatched source label")
