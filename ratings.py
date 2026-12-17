"""Outlet bias: average of Media Bias/Fact Check and Ad Fontes Media, on one -2..+2 scale.

Each rater uses its own scale, so each is mapped linearly so that its own published
category boundaries line up:

  common scale   0 = dead centre, ±0.5 = edge of "centre", ±2 = strongly partisan
  MBFC           score -10..+10; "Least Biased" is within ±2, "Extreme" starts at ±8   -> score / 4
  Ad Fontes      score -42..+42; "Middle" is within ±6, "Hyper-Partisan" starts at ±18 -> score / 12

Both are clipped to ±2, then averaged (one rater alone if the other doesn't rate the outlet).
An outlet counts as left or right only if its average is beyond ±0.5, i.e. outside the
centre band of both raters on average.
"""
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CENTER_BAND = 0.5   # |score| below this = center
STRONG = 1.25       # |score| at or above this = left/right rather than lean left/right


def _clip(x):
    return max(-2.0, min(2.0, x))


def normalise(rater, score):
    return _clip(score / 4 if rater == "mbfc" else score / 12)


@lru_cache(maxsize=1)
def table():
    return json.loads((ROOT / "ratings.json").read_text())


@lru_cache(maxsize=None)
def score(outlet):
    """Combined bias score for an outlet, or 0.0 (center) if it has no ratings."""
    r = table()["outlets"].get(outlet)
    if not r:
        return 0.0
    vals = [normalise(k, v["score"]) for k, v in r.items() if k in ("mbfc", "adfontes")]
    return round(sum(vals) / len(vals), 2)


def side(s):
    return "left" if s <= -CENTER_BAND else "right" if s >= CENTER_BAND else "center"


def label(s):
    if abs(s) < CENTER_BAND:
        return "Center"
    lean = "Left" if s < 0 else "Right"
    return lean if abs(s) >= STRONG else f"Lean {lean.lower()}"


def details(outlet):
    """Everything the About page shows for one outlet."""
    r = table()["outlets"].get(outlet, {})
    s = score(outlet)
    return {"outlet": outlet, "mbfc": r.get("mbfc"), "adfontes": r.get("adfontes"),
            "score": s, "side": side(s), "label": label(s)}
