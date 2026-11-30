"""Tiny on-disk cache (gzip+json) so repeated searches are instant and don't hammer the search engines.
Location: $PH_HOME (default ~/.pricehunter). Every failure is swallowed: the cache is only an optimisation."""
import gzip
import hashlib
import json
import os
import time


def base_dir():
    return os.environ.get("PH_HOME") or os.path.join(os.path.expanduser("~"), ".pricehunter")


def _path(key):
    return os.path.join(base_dir(), "cache", hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json.gz")


def get(key, ttl):
    try:
        p = _path(key)
        if time.time() - os.path.getmtime(p) > ttl:
            return None
        with gzip.open(p, "rt", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def set(key, value):          # noqa: A001 (mirrors dict-like API)
    try:
        p = _path(key)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump(value, f)
    except Exception:
        pass
