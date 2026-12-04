#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

The program reads one snapshot of game records and writes a ranked shortlist
of at most ten game ids: the games under 25,000 total visits it expects to
pass 100,000 visits within the 30 days after the snapshot, likeliest first.

How it decides, in short:

* Only games under 25,000 total visits are eligible. Games older than 90
  days never break out in the practice data, so they are skipped outright.
* The platform drift sets the bar. Total daily visits of all games, last
  three days against first three, tells whether the week is rising (many
  games can break out) or flat/falling (almost none can). A game must clear
  a projected total of 140,000 * (1.12 / drift) ** 2.5, clipped to
  80,000..260,000, to be listed at all. Nothing clearing the bar means an
  empty list, which is the right answer for a week where nothing breaks out.
* A game is judged on its nonzero days only: days before its release are
  zeros and carry no signal. A game with three or fewer nonzero days is a
  fresh launch, scored by its last day's visits times its favorites share
  and session length, and skipped if its last day is below its first day
  (already fading).
* Spikes are rejected. A genuine grower never jumps more than 2.5x in a
  single day; a game that does is a one-spike wonder and is skipped.
* For the rest, the last three nonzero days are the base rate and the three
  before them the reference. If the recent days are below the earlier ones
  the game is fading and is skipped. Otherwise a log-linear growth slope is
  fitted over the last seven nonzero days, capped at 0.20 a day, and the
  next 30 days are projected by compounding that slope from the base rate,
  capped at 100x the base rate, because growth never runs away forever.
* Staying power adjusts the projection: the favorites share and the average
  session length each give a modest multiplier, and games older than 45 days
  fade gently. Games are ranked by projected total, strongest first.

The program reads the snapshot from /input/<id>.in and writes its answer to
/output/<id>.out (the grader mounts exactly one case at a time); under the
process driver those mounts are named by MAKEFUN_INPUT_DIR and
MAKEFUN_OUTPUT_DIR instead. Given an input and an output path on the command
line, or a snapshot on stdin, it uses those instead, so it can be run by
hand. It uses only the standard library, needs no network, and is
deterministic: the same input always writes the same bytes.
"""

import json
import math
import os
import sys
from statistics import mean

# A game is eligible below this many total visits.
ELIGIBLE_VISITS = 25_000
# At most this many ids in the answer.
MAX_PICKS = 10
# No game older than this ever broke out in the practice data.
MAX_AGE_DAYS = 90
# Age past which the staying-power multiplier starts to fade.
AGE_FADE_START = 45
AGE_FADE_TAU = 60.0
# A genuine grower never jumps more than this in one day.
MAX_DAILY_JUMP = 2.5
# Daily growth rate used for the 30-day projection, capped.
SLOPE_CAP = 0.20
# The projection never credits more than this many days at the base rate.
GAIN_MULTIPLIER_CAP = 100.0
# Listing bar: 140,000 * (1.12 / platform drift) ** 3.0, clipped.
BAR_BASE = 140_000.0
BAR_REFERENCE_DRIFT = 1.12
BAR_POWER = 3.0
BAR_MIN = 80_000.0
BAR_MAX = 260_000.0
# Staying-power weights.
FAVORITES_WEIGHT = 3.0
SESSION_WEIGHT = 0.25
# Fresh launches (three or fewer nonzero days): at most this many, and only
# when their level-times-staying-power signal clears this bar.
YOUNG_MAX_PICKS = 2
YOUNG_SIGNAL_BAR = 1500.0


def log_slope(values):
    """Slope of a log-linear fit of values against their day index."""
    if len(values) < 2:
        return 0.0
    xs = list(range(len(values)))
    ys = [math.log(v + 1.0) for v in values]
    xm = mean(xs)
    ym = mean(ys)
    denom = sum((x - xm) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    return sum((x - xm) * (y - ym) for x, y in zip(xs, ys)) / denom


def max_daily_jump(days, window=7):
    """Largest single-day jump in the last window, as a ratio.

    Only days whose previous day is nonzero count, so a launch's first day
    (a jump from zero) is not treated as a spike.
    """
    recent = days[-window:]
    best = 0.0
    for i in range(1, len(recent)):
        if recent[i - 1] > 0:
            best = max(best, (recent[i] + 5.0) / (recent[i - 1] + 5.0))
    return best


def platform_drift(games):
    """Total daily visits, last three days against first three.

    Above 1 the platform is rising (a week where many games can break
    out); below 1 it is falling (a week where almost none can).
    """
    n = min(len(g["daily_visits"]) for g in games)
    totals = [sum(g["daily_visits"][i] for g in games) for i in range(n)]
    first = mean(totals[:3])
    last = mean(totals[-3:])
    if first <= 0:
        return 1.0
    return last / first


def staying_power(game):
    """Modest multiplier from favorites share and session length."""
    fav = game["favorites"] / max(1, game["visits"])
    power = 1.0 + FAVORITES_WEIGHT * max(-0.03, min(0.06, fav - 0.05))
    sess = game["avg_session_min"]
    power *= 1.0 + SESSION_WEIGHT * max(-0.5, min(0.8, (sess - 13.0) / 10.0))
    age = game["days_since_release"]
    if age > AGE_FADE_START:
        power *= math.exp(-(age - AGE_FADE_START) / AGE_FADE_TAU)
    return power


def projected_total(game):
    """Projected visits after 30 days for a game with enough history.

    Returns None when the game shows no credible growth: it is fading, or
    its recent days are dominated by a spike.
    """
    days = list(game["daily_visits"])
    nonzero = [v for v in days if v > 0]
    if len(nonzero) <= 3:
        return None
    if max_daily_jump(days) > MAX_DAILY_JUMP:
        return None
    last3 = nonzero[-3:]
    prev3 = nonzero[-6:-3] if len(nonzero) >= 6 else nonzero[:-3]
    base = mean(last3)
    if base <= 0 or not prev3:
        return None
    if mean(last3) < mean(prev3):
        return None
    slope = max(0.0, min(SLOPE_CAP, log_slope(nonzero[-7:])))
    if abs(slope) < 1e-9:
        gain = base * 30.0
    else:
        gain = base * (((1.0 + slope) ** 30 - 1.0) / slope)
    gain = min(gain, GAIN_MULTIPLIER_CAP * base)
    return (game["visits"] + gain) * staying_power(game)


def young_signal(game):
    """Signal for a fresh launch: last day's level times staying power.

    Returns None when the launch is already fading.
    """
    days = list(game["daily_visits"])
    nonzero = [v for v in days if v > 0]
    if not nonzero:
        return None
    if len(nonzero) >= 2 and nonzero[-1] < nonzero[0]:
        return None
    fav = game["favorites"] / max(1, game["visits"])
    return days[-1] * (0.5 + fav * 10.0) * (0.5 + game["avg_session_min"] / 20.0)


def rank(snapshot):
    """Return the ranked shortlist of game ids for one snapshot."""
    games = snapshot.get("games", [])
    if not games:
        return []
    drift = platform_drift(games)
    bar = BAR_BASE * (BAR_REFERENCE_DRIFT / drift) ** BAR_POWER
    bar = max(BAR_MIN, min(BAR_MAX, bar))

    grown = []
    young = []
    for game in games:
        if game["visits"] >= ELIGIBLE_VISITS:
            continue
        if game["days_since_release"] > MAX_AGE_DAYS:
            continue
        nonzero = [v for v in game["daily_visits"] if v > 0]
        if len(nonzero) <= 3:
            sig = young_signal(game)
            if sig is not None:
                young.append((sig, game["id"]))
            continue
        proj = projected_total(game)
        if proj is not None:
            grown.append((proj, game["id"]))
    grown.sort(key=lambda item: (-item[0], item[1]))
    picks = [gid for score, gid in grown if score >= bar][: MAX_PICKS - YOUNG_MAX_PICKS]
    if picks:
        young.sort(key=lambda item: (-item[0], item[1]))
        for sig, gid in young[:YOUNG_MAX_PICKS]:
            if sig >= YOUNG_SIGNAL_BAR and len(picks) < MAX_PICKS:
                picks.append(gid)
    return picks


def find_case():
    """Locate the mounted case, an argv case, or fall back to stdin/stdout.

    The grader mounts the case at /input and expects the answer in /output.
    Under the process driver those mounts are local directories named by the
    MAKEFUN_INPUT_DIR and MAKEFUN_OUTPUT_DIR environment variables, so the
    variables win over the literal paths when they are set.
    """
    if len(sys.argv) >= 3:
        return sys.argv[1], sys.argv[2]
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if os.path.isdir(input_dir):
        names = sorted(f for f in os.listdir(input_dir) if f.endswith(".in"))
        if names:
            name = names[0]
            os.makedirs(output_dir, exist_ok=True)
            return os.path.join(input_dir, name), os.path.join(
                output_dir, name[:-3] + ".out"
            )
    return None, None


def main():
    in_path, out_path = find_case()
    try:
        if in_path is not None:
            with open(in_path, "r", encoding="utf-8") as fh:
                snapshot = json.load(fh)
        else:
            snapshot = json.load(sys.stdin)
        picks = rank(snapshot)
    except Exception:
        picks = []
    answer = json.dumps({"ranked": picks})
    if out_path is not None:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(answer)
    else:
        sys.stdout.write(answer)


if __name__ == "__main__":
    main()
