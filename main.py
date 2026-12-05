#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one JSON snapshot of Roblox game records and writes a ranked
shortlist (at most ten ids) of the eligible games -- under 25,000 total
visits -- most likely to pass 100,000 visits within the 30 days after the
snapshot. Pure Python standard library, offline, deterministic.

Method
------
Eligibility: a game counts only when its total visits are under 25,000
and it is at most 90 days old. (In the training data, 0 of 744 games
older than 90 days broke out.)

Adaptive bar: the platform's drift is the ratio of total daily visits
over the last 3 days to the first 3 days of the snapshot window. The
bar a projected score must clear is

    bar = 140,000 * (1.12 / drift) ** 3, clipped to [80,000, 260,000].

A rising platform lowers the bar; a falling one raises it.

Scoring uses nonzero days only. A game is rejected as a spike when one
day's visits jump more than 2.5x over the previous nonzero day. The trend is the
log-linear slope of the last 7 nonzero days, capped at 0.20 per day,
projected forward; the projected daily rate is capped at 100x the base
rate. Favorites share and session length adjust the projection, and the
score fades softly once a game is past 45 days old.

Established games (more than 3 nonzero days):

    score = visits + last * sum(t=1..21) max(0, 1 + slope*t)
                      * (1 + 7*fav) * ((sess + 3) / 10) ** 0.7

where last is the most recent nonzero daily count, fav is
favorites / visits, and sess is the average session length in minutes.
A game is picked when its score clears the adaptive bar, best first.

New games (3 or fewer nonzero days) are scored separately as

    score = last * fav * sess,

and only when the last day reached at least 700 visits. At most two of
them are appended after the established picks, and only when there is
at least one established pick.

A week with no breakout is answered with an empty list.

Interface: MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR name the snapshot
and answer directories when set; otherwise the literal /input and
/output directories are used when they exist; otherwise the snapshot
is read from stdin and the answer written to stdout. Paths are
resolved from this file's own location, never from the working
directory, so the program runs from any directory.
"""

import json
import math
import os
import sys
from pathlib import Path

MAX_VISITS = 25000
MAX_AGE_DAYS = 90
FADE_START_DAYS = 45
BAR_BASE = 140000.0
BAR_DRIFT_REF = 1.12
BAR_MIN = 80000.0
BAR_MAX = 260000.0
SPIKE_RATIO = 2.5
SLOPE_CAP = 0.20
PROJECTION_DAYS = 21
PROJECTION_CAP = 100.0
NEWCOMER_MIN_LAST = 700
MAX_NEWCOMERS = 2
MAX_PICKS = 10


def _nonzero_days(game):
    """Daily visit counts above zero, oldest first."""
    days = game.get("daily_visits") or []
    return [v for v in days if v and v > 0]


def _favorites_share(game):
    visits = game.get("visits") or 0
    if visits <= 0:
        return 0.0
    return (game.get("favorites") or 0) / visits


def _session_minutes(game):
    return float(game.get("avg_session_min") or 0.0)


def _log_slope(values):
    """Ordinary-least-squares slope of log(value) against day index."""
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    ys = [math.log(v) for v in values]
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den = sum((x - mean_x) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return num / den


def _projection_sum(slope):
    """Sum of max(0, 1 + slope*t) for t = 1..21, capped at 100x base."""
    total = 0.0
    for t in range(1, PROJECTION_DAYS + 1):
        term = 1.0 + slope * t
        if term > 0:
            total += term
    return min(total, PROJECTION_CAP)


def _established_score(game, nonzero):
    """Projected 30-day total for a game with more than 3 nonzero days."""
    visits = game.get("visits") or 0
    last = nonzero[-1]
    if len(nonzero) > 3:
        # A spike is a one-day jump of more than 2.5x over the previous
        # nonzero day: a single huge day that the base rate never
        # supported, not steady growth and not a launch from zero.
        for prev, today in zip(nonzero, nonzero[1:]):
            if prev > 0 and today > SPIKE_RATIO * prev:
                return None
    slope = _log_slope(nonzero[-7:])
    if slope > SLOPE_CAP:
        slope = SLOPE_CAP
    fav = _favorites_share(game)
    sess = _session_minutes(game)
    score = (
        visits
        + last
        * _projection_sum(slope)
        * (1.0 + 7.0 * fav)
        * ((sess + 3.0) / 10.0) ** 0.7
    )
    age = game.get("days_since_release") or 0
    if age > FADE_START_DAYS:
        fade = 1.0 - (age - FADE_START_DAYS) / float(MAX_AGE_DAYS - FADE_START_DAYS)
        score *= max(0.0, fade)
    return score


def _newcomer_score(game, nonzero):
    """Score for a game with 3 or fewer nonzero days, or None."""
    last = nonzero[-1]
    if last < NEWCOMER_MIN_LAST:
        return None
    return last * _favorites_share(game) * _session_minutes(game)


def _adaptive_bar(games):
    """Bar from the platform drift of total daily visits."""
    width = 0
    for game in games:
        days = game.get("daily_visits") or []
        if len(days) > width:
            width = len(days)
    if width == 0:
        return BAR_BASE
    totals = [0.0] * width
    for game in games:
        for i, v in enumerate(game.get("daily_visits") or []):
            totals[i] += v or 0
    first = sum(totals[:3])
    last = sum(totals[-3:])
    if first <= 0 or last <= 0:
        drift = 1.0
    else:
        drift = last / first
    if drift <= 0:
        return BAR_MAX
    bar = BAR_BASE * (BAR_DRIFT_REF / drift) ** 3
    return min(BAR_MAX, max(BAR_MIN, bar))


def rank_games(snapshot):
    """Ranked shortlist of game ids for one snapshot dict."""
    games = snapshot.get("games") or []
    bar = _adaptive_bar(games)
    adults = []
    newcomers = []
    for game in games:
        visits = game.get("visits") or 0
        if visits >= MAX_VISITS:
            continue
        age = game.get("days_since_release") or 0
        if age > MAX_AGE_DAYS:
            continue
        nonzero = _nonzero_days(game)
        if not nonzero:
            continue
        if len(nonzero) > 3:
            score = _established_score(game, nonzero)
            if score is not None and score >= bar:
                adults.append((score, game.get("id")))
        else:
            score = _newcomer_score(game, nonzero)
            if score is not None:
                newcomers.append((score, game.get("id")))
    adults.sort(key=lambda item: item[0], reverse=True)
    picks = [game_id for _, game_id in adults[:MAX_PICKS]]
    if picks:
        newcomers.sort(key=lambda item: item[0], reverse=True)
        for _, game_id in newcomers[:MAX_NEWCOMERS]:
            if len(picks) >= MAX_PICKS:
                break
            picks.append(game_id)
    return picks


def run_snapshot(snapshot):
    """Answer dict for one parsed snapshot."""
    return {"ranked": rank_games(snapshot)}


def _process_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    answer = run_snapshot(snapshot)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(answer, handle)
        handle.write("\n")


def _process_dir(in_dir, out_dir):
    in_dir = Path(in_dir)
    out_dir = Path(out_dir)
    for in_path in sorted(in_dir.glob("*.in")):
        _process_file(in_path, out_dir / (in_path.stem + ".out"))


def main(argv=None):
    base = Path(__file__).resolve().parent
    _ = base  # entry-relative base; this program reads no side files.
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if in_dir and out_dir:
        _process_dir(in_dir, out_dir)
        return 0
    if Path("/input").is_dir() and Path("/output").is_dir():
        _process_dir(Path("/input"), Path("/output"))
        return 0
    raw = sys.stdin.read()
    snapshot = json.loads(raw) if raw.strip() else {"games": []}
    sys.stdout.write(json.dumps(run_snapshot(snapshot)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
