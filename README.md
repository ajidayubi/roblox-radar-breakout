# Undervisited Radar — Rank the Next Roblox Breakout

[![competition](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ajidayubi/roblox-radar-breakout/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ajidayubi/roblox-radar-breakout/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the make.fun competition
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

## What it does

`main.py` is a pure-Python (standard library only), offline program that
reads one JSON snapshot of Roblox game records and writes a ranked
shortlist of the game ids most likely to pass 100,000 total visits
within the 30 days after the snapshot. Only games under 25,000 total
visits may appear, at most 10, first = surest. An empty list is the
correct answer for a week in which nothing is on track to break out.

## How it ranks

- **Eligibility.** Games with 25,000+ visits are out, games older than
  90 days are out, and a game whose daily visits jump more than 2.5x
  in a single day is a one-spike wonder and is rejected.
- **Adaptive bar.** Platform drift is the ratio of all games' total
  daily visits over the last 3 days to the first 3 days; the bar is
  `140,000 * (1.12 / drift) ** 3`, clipped to 80,000–260,000. Rising
  weeks let many games through, flat weeks almost none.
- **Established games** (more than 3 nonzero days) are scored from
  their nonzero days only: the log-linear slope of the last 7 nonzero
  days, capped at 0.20/day, projected 21 days ahead as a linear
  accumulation, adjusted by favorites ratio and session length, added
  to visits so far. A game is picked when that projected total clears
  the week's bar.
- **Brand-new games** (at most 3 nonzero days) are scored from
  last-day level × favorites ratio × session length, and only ones
  already pulling at least 700 visits on their last day count. At most
  2 are appended after the established picks, only when at least one
  established game was picked.

## Interface

The grader mounts one case as a file: the entry reads
`<input-dir>/<id>.in` and writes `<output-dir>/<id>.out`. The input
directory comes from `MAKEFUN_INPUT_DIR` (else `/input`), the output
directory from `MAKEFUN_OUTPUT_DIR` (else `/output`). With neither
directory present it falls back to reading the snapshot from stdin
and writing `{"ranked": [...]}` to stdout, so it runs by hand too:

```sh
python3 main.py < snapshot.json
```

## Local result

Against the kit's 13 public examples the program passes all 13:
the worked example scores 1.0, the 9 breakout weeks score 0.41–0.86
(pass bar 0.4), and the 3 no-breakout weeks correctly return an
empty list. Run it with the kit's local grader:

```sh
node cli/makefun.mjs grade-local --kit <kit dir> --bot <repo dir> --driver process --json
```

## License

MIT. See [LICENSE](LICENSE).
