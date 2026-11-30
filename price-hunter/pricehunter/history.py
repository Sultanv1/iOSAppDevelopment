"""Search history on disk: lets the page show 'last time the best price was X, now Y'."""
import json
import os
import re
import time

from . import cache


def _file():
    return os.path.join(cache.base_dir(), "history.json")


def key_of(q):
    q = (q or "").strip()
    if q.startswith("http"):
        from .pipeline import strip_tracking
        return strip_tracking(q).lower()
    return " ".join(re.findall(r"\S+", q.lower()))


def load():
    try:
        with open(_file(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def previous(q):
    k = key_of(q)
    for e in reversed(load()):
        if e.get("key") == k:
            return e
    return None


def record(q, name, best, store, ref):
    """best = landed SAR of the best offer (or None)."""
    try:
        items = load()
        items.append({"q": q, "key": key_of(q), "ts": time.time(), "name": name or "", "best": best,
                      "store": store or "", "ref": ref})
        os.makedirs(os.path.dirname(_file()), exist_ok=True)
        with open(_file(), "w", encoding="utf-8") as f:
            json.dump(items[-200:], f, ensure_ascii=False)
    except Exception:
        pass


def recent(n=8):
    seen, out = set(), []
    for e in reversed(load()):
        if e["key"] not in seen:
            seen.add(e["key"])
            out.append({"q": e["q"], "name": e["name"], "best": e["best"], "ts": e["ts"]})
        if len(out) >= n:
            break
    return out
