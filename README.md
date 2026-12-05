# Undervisited Radar — Roblox Breakout Forecast

[![Undervisited Radar](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ajidayubi/roblox-radar-breakout/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ajidayubi/roblox-radar-breakout/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for [Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4) on make.fun.

## What it does

`main.py` reads one JSON snapshot of Roblox game records and writes a
ranked shortlist (at most 10 ids) of the games under 25,000 total visits
most likely to pass 100,000 visits within the 30 days after the
snapshot. Pure Python standard library, offline, deterministic.

## Method

- **Eligibility:** visits under 25,000 and age at most 90 days.
- **Adaptive bar:** the platform drift (total daily visits, last 3 days
  vs first 3 days) sets the bar a projected score must clear:
  `140,000 * (1.12 / drift) ** 3`, clipped to `[80,000, 260,000]`.
- **Scoring (nonzero days only):** one-day spikes over 2.5x are
  rejected; the trend is the log-linear slope of the last 7 nonzero
  days (capped at 0.20/day) projected 21 days ahead (capped at 100x the
  base rate); favorites share and session length adjust the projection;
  the score fades softly after 45 days old.
- **Established games** (more than 3 nonzero days):
  `score = visits + last * sum(t=1..21) max(0, 1 + slope*t) * (1 + 7*fav) * ((sess + 3) / 10) ** 0.7`,
  picked when the score clears the bar, best first.
- **New games** (3 or fewer nonzero days): `score = last * fav * sess`,
  only when the last day reached at least 700 visits; at most two are
  appended after the established picks, and only when there is at least
  one established pick.
- **A week with no breakout is answered with an empty list.**

## Run

```sh
python3 main.py < snapshot.json
```

Or with directories (the harness sets these):

```sh
MAKEFUN_INPUT_DIR=/input MAKEFUN_OUTPUT_DIR=/output python3 main.py
```

Without those variables, `/input` and `/output` are used when they
exist; otherwise the snapshot is read from stdin and the answer is
written to stdout as `{"ranked": [...]}`.

## License

MIT — see [LICENSE](LICENSE).
