# Undervisited Radar: Rank the Next Roblox Breakout

[![competition](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ajidayubi/roblox-radar-breakout/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/ajidayubi/roblox-radar-breakout/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the make.fun competition
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

## What it does

`main.py` (pure Python standard library, no network) reads one snapshot of
Roblox game records and writes a ranked shortlist of at most ten game ids:
the games under 25,000 total visits it expects to pass 100,000 visits
within the 30 days after the snapshot, likeliest first. The grader runs it
as `python3 -P -s /bot/main.py`; it reads the case from `/input/<id>.in`
and writes its answer to `/output/<id>.out`. Given input and output paths
on the command line, or a snapshot on stdin, it uses those instead, so it
can be run by hand. It is deterministic: the same input always writes the
same bytes, and it runs each case in well under a second.

## How it decides

* Only games under 25,000 total visits are eligible. Games older than 90
  days never break out in the practice data, so they are skipped outright.
* The platform drift sets the bar. Total daily visits of all games, last
  three days against first three, tells whether the week is rising (many
  games can break out) or flat/falling (almost none can). A game must clear
  a projected total of 140,000 * (1.12 / drift) ** 3.0, clipped to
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

## Local results

On the kit's 13 public examples, checked with the kit's own checker, the
entry passes all 13 (100 of 100 dev points): ex1 1.00, p01 0.47, p02 0.47,
p03 0.59, p04 0.55, p05 0.80, p06 0.59, p07 0.41, p08 0.73, p09 0.49, and the
three no-breakout weeks p10–p12 1.00 each with an empty list. The public
examples are practice data; the hidden snapshots are different weeks, so
no rank is promised.

## Run it

```sh
python3 main.py examples/input/p01.in /tmp/p01.out
cat /tmp/p01.out
```
