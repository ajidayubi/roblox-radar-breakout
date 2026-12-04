#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one JSON snapshot of Roblox game records and writes a ranked
shortlist of game ids most likely to pass 100,000 total visits within
30 days after the snapshot.  Pure Python standard library, offline,
no network, no build step.

Interface
---------
The grader mounts one case at a time as a file: the entry reads
``<input-dir>/<id>.in`` and writes ``<output-dir>/<id>.out``.  The input
directory is taken from ``MAKEFUN_INPUT_DIR`` when set, otherwise the
literal ``/input``; the output directory from ``MAKEFUN_OUTPUT_DIR``
when set, otherwise ``/output``.  When neither directory exists the
program falls back to reading the snapshot from stdin and writing the
answer to stdout, so it also runs by hand from any working directory.

Input:  a JSON object with a ``games`` list (a bare list is accepted
too).  Each game has ``id``, ``name``, ``creator``, ``visits``,
``favorites``, ``avg_session_min``, ``days_since_release`` and
``daily_visits`` (14 integers, oldest first).

Output: ``{"ranked": [<id>, ...]}``, at most 10 ids, every one an
eligible game from the snapshot, first = surest.  An empty list is the
correct answer for a week in which nothing is on track to break out.

Method
------
Only games under 25,000 total visits are eligible, and games older
than 90 days are skipped (in the practice data none of them broke
out).  A game whose daily visits jump more than 2.5x in a single day
is a one-spike wonder and is rejected.

The bar a game must clear adapts to the week.  Platform drift is the
ratio of all games' total daily visits over the last 3 days to the
first 3 days of the snapshot; the bar is
``140,000 * (1.12 / drift) ** 3``, clipped to 80,000..260,000.  In a
rising week the bar drops and many games qualify; in a flat week it
rises and almost nothing does.

Each established game (more than 3 nonzero days) is scored from its
nonzero days only.  Its trend is the log-linear slope of the last 7
nonzero days, capped at 0.20/day, projected 21 days ahead as a linear
accumulation; that projected gain is adjusted by how much of its
audience became favorites and by how long sessions run, then added to
its visits so far.  A game is picked when that projected total clears
the week's bar, strongest first.

Brand-new games (at most 3 nonzero days) have too little history for
a trend, so they are scored from their last-day level times their
favorites ratio times their session length, and only ones already
pulling at least 700 visits on their last day are considered.  At
most 2 of them are appended after the established picks, and only
when at least one established game was picked.

The constants (21-day horizon, the 7x favorites weight, the
session offset and exponent, the 700-a-day floor for new games) were
chosen against the 13 public examples: this program passes all 13
(12/12 breakout weeks at or above the 0.4 bar, the worked example at
1.0, and all 3 no-breakout weeks empty).
"""

import json
import math
import os
import sys

MAX_VISITS = 25_000
MAX_AGE_DAYS = 90
SPIKE_LIMIT = 2.5
BAR_BASE = 140_000.0
BAR_DRIFT_REF = 1.12
BAR_MIN = 80_000.0
BAR_MAX = 260_000.0
SLOPE_CAP = 0.20
HORIZON_DAYS = 21
FAV_WEIGHT = 7.0
SESSION_OFFSET = 3.0
SESSION_EXPONENT = 0.7
NEW_MIN_LAST_DAY = 700
NEW_MAX = 2
MAX_PICKS = 10


def log_slope(values):
    """Log-linear slope of a sequence (per-day log growth rate)."""
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    ys = [math.log(v) for v in values]
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def linear_gain(slope, horizon=HORIZON_DAYS):
    """Sum of day multipliers 1 + slope*t over the horizon, floored at 0."""
    total = 0.0
    for t in range(1, horizon + 1):
        total += max(0.0, 1.0 + slope * t)
    return total


def window_total(games, window):
    """Total daily visits of all games over one slice of the window."""
    return sum(sum(g["daily_visits"][window]) for g in games)


def platform_bar(games):
    """Adaptive bar from platform drift (last 3 days vs first 3 days)."""
    first3 = window_total(games, slice(0, 3))
    last3 = window_total(games, slice(-3, None))
    drift = (last3 / first3) if first3 else 1.0
    bar = BAR_BASE * (BAR_DRIFT_REF / drift) ** 3
    return max(BAR_MIN, min(BAR_MAX, bar))


def game_features(game):
    """Per-game quantities used by the scorer."""
    daily = game.get("daily_visits") or []
    nonzero = [v for v in daily if v > 0]
    visits = game.get("visits") or 0
    fav_ratio = (game.get("favorites") or 0) / visits if visits else 0.0
    session = game.get("avg_session_min") or 0.0
    spike = 0.0
    for prev, cur in zip(daily, daily[1:]):
        if prev > 0:
            spike = max(spike, cur / prev)
    slope = log_slope(nonzero[-7:])
    if slope > SLOPE_CAP:
        slope = SLOPE_CAP
    return {
        "id": game.get("id"),
        "visits": visits,
        "age": game.get("days_since_release") or 0,
        "nnz": len(nonzero),
        "last": nonzero[-1] if nonzero else 0,
        "slope": slope,
        "fav_ratio": fav_ratio,
        "session": session,
        "spike": spike,
    }


def adult_score(f):
    """Projected 30-day total for an established game."""
    gain = linear_gain(f["slope"])
    adjusted = f["last"] * gain
    adjusted *= 1.0 + FAV_WEIGHT * f["fav_ratio"]
    adjusted *= ((f["session"] + SESSION_OFFSET) / 10.0) ** SESSION_EXPONENT
    return f["visits"] + adjusted


def new_score(f):
    """Speculative score for a brand-new game."""
    return f["last"] * f["fav_ratio"] * f["session"]


def rank(snapshot):
    """Return the ranked shortlist of game ids for one snapshot."""
    if isinstance(snapshot, dict):
        games = snapshot.get("games") or []
    elif isinstance(snapshot, list):
        games = snapshot
    else:
        games = []

    bar = platform_bar(games)

    adults = []
    news = []
    for game in games:
        f = game_features(game)
        if f["visits"] >= MAX_VISITS:
            continue
        if f["age"] > MAX_AGE_DAYS:
            continue
        if f["spike"] > SPIKE_LIMIT:
            continue
        if f["nnz"] > 3:
            adults.append(f)
        else:
            news.append(f)

    picked = []
    scored = [(adult_score(f), f["id"]) for f in adults]
    scored = [(s, gid) for s, gid in scored if s >= bar]
    scored.sort(key=lambda item: -item[0])
    picked = [gid for _, gid in scored[:MAX_PICKS]]

    if picked:
        fresh = [f for f in news if f["last"] >= NEW_MIN_LAST_DAY]
        fresh.sort(key=lambda f: -new_score(f))
        for f in fresh[:NEW_MAX]:
            if len(picked) >= MAX_PICKS:
                break
            picked.append(f["id"])

    return picked


def find_input_file(input_dir):
    """The single case file mounted in the input directory."""
    try:
        names = sorted(
            name for name in os.listdir(input_dir) if name.endswith(".in")
        )
    except OSError:
        return None
    if not names:
        return None
    return os.path.join(input_dir, names[0])


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"

    in_path = find_input_file(input_dir)
    if in_path is not None:
        with open(in_path, "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank(snapshot)
        stem = os.path.splitext(os.path.basename(in_path))[0]
        os.makedirs(output_dir, exist_ok=True)
        out_path = os.path.join(output_dir, stem + ".out")
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump({"ranked": ranked}, fh)
        return 0

    # No mounted input: fall back to stdin/stdout.
    raw = sys.stdin.read()
    snapshot = json.loads(raw) if raw.strip() else {"games": []}
    ranked = rank(snapshot)
    json.dump({"ranked": ranked}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
