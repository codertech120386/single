"""Request parameters for app.py: parsing and clamping, kept apart so they can be unit-tested."""


def parse_query(query: str) -> dict:
    """'a=1&b=2' -> {'a': '1', 'b': '2'}. Pairs without '=' are ignored; a later key wins."""
    return dict(p.split("=", 1) for p in query.split("&") if "=" in p)


def clamp_int(args: dict, key: str, default: int, lo: int, hi: int) -> int:
    """args[key] as an int within [lo, hi]; default when absent. A non-number raises ValueError."""
    return max(lo, min(int(args.get(key, str(default))), hi))


def clamp_seconds(args: dict, key: str, default_ms: float, hi_s: float) -> float:
    """args[key] milliseconds as seconds, at most hi_s."""
    return min(float(args.get(key, str(default_ms))) / 1000.0, hi_s)
