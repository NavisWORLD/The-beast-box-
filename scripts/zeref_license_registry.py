"""Canonical source and license policy for the Zeref self-study pipeline.

The producer, selector, growing-corpus gate, and Appetite consumer share
these rules. This registry does not replace the separate general-purpose
RAWRPHOS corpus policy.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

STUDY_SOURCE_REGISTRY = {
    "wikipedia": {
        "license": "CC-BY-SA-4.0",
        "host": "en.wikipedia.org",
        "path_prefix": "/wiki/",
    },
    "duckduckgo instant answer (wikipedia abstract)": {
        "license": "CC-BY-SA-4.0",
        "host": "en.wikipedia.org",
        "path_prefix": "/wiki/",
    },
    "simple english wikipedia": {
        "license": "CC-BY-SA-4.0",
        "host": "simple.wikipedia.org",
        "path_prefix": "/wiki/",
    },
    "wiktionary": {
        "license": "CC-BY-SA-4.0",
        "host": "en.wiktionary.org",
        "path_prefix": "/wiki/",
    },
    "wikidata": {
        "license": "CC0-1.0",
        "host": "www.wikidata.org",
        "path_pattern": re.compile(r"/wiki/Q[1-9][0-9]*"),
    },
}

STUDY_LICENSES = frozenset(rule["license"] for rule in STUDY_SOURCE_REGISTRY.values())
APPETITE_ACCEPTED_LICENSES = STUDY_LICENSES | frozenset({"PUBLIC-DOMAIN", "original"})


def _safe_https_url(url: str):
    if not isinstance(url, str) or not url.strip():
        return None
    try:
        parsed = urlparse(url.strip())
        port = parsed.port
    except ValueError:
        return None
    if (parsed.scheme != "https" or not parsed.hostname
            or parsed.username or parsed.password or port not in (None, 443)):
        return None
    return parsed


def is_approved_study_origin(url: str, license_name: str) -> bool:
    """Validate a canonical open-source URL and its exact license."""
    parsed = _safe_https_url(url)
    if parsed is None:
        return False
    for rule in STUDY_SOURCE_REGISTRY.values():
        if license_name != rule["license"] or parsed.hostname != rule["host"]:
            continue
        if "path_prefix" in rule and parsed.path.startswith(rule["path_prefix"]) and len(parsed.path) > len(rule["path_prefix"]):
            return True
        if "path_pattern" in rule and rule["path_pattern"].fullmatch(parsed.path):
            return True
    return False


def is_approved_study_source(source_name: str, url: str, license_name: str) -> bool:
    """Validate source label, canonical URL, and license as one registry entry."""
    if not isinstance(source_name, str):
        return False
    rule = STUDY_SOURCE_REGISTRY.get(source_name.strip().lower())
    return bool(rule and license_name == rule["license"] and is_approved_study_origin(url, license_name))
