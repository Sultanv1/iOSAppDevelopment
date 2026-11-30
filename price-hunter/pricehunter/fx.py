"""Free exchange rates, no API key. Frankfurter (ECB) first, open.er-api.com as fallback."""
import requests

_cache = {}


def _frankfurter(cur):
    r = requests.get("https://api.frankfurter.dev/v1/latest",
                     params={"base": cur, "symbols": "SAR"}, timeout=10)
    r.raise_for_status()
    return float(r.json()["rates"]["SAR"])


def _er_api(cur):
    r = requests.get(f"https://open.er-api.com/v6/latest/{cur}", timeout=10)
    r.raise_for_status()
    return float(r.json()["rates"]["SAR"])


def rate_to_sar(cur):
    """Return (rate, source). Raises RuntimeError if every source fails."""
    cur = (cur or "").upper()
    if cur == "SAR":
        return 1.0, "SAR"
    if cur in _cache:
        return _cache[cur]
    errs = []
    for name, fn in (("frankfurter.dev (ECB)", _frankfurter), ("open.er-api.com", _er_api)):
        try:
            _cache[cur] = (fn(cur), name)
            return _cache[cur]
        except Exception as e:  # network, unsupported currency, bad payload
            errs.append(f"{name}: {type(e).__name__}")
    raise RuntimeError(f"no rate for {cur} ({'; '.join(errs)})")
