# M7 Niche and Trend Analyst

Owner: `Artfever`. Issue #16.

Reads every card with its vector from M6, groups them with k-means, names each group by words that many
of its cards use and other groups do not, builds a monthly series and lists gaps. The result is stored in M6.
No language model is used.

| Endpoint | Purpose |
| --- | --- |
| `POST /analyze` | Recompute and store |
| `GET /niches`, `GET /gaps` | Read the stored result |

Scheduled run: `python -m src.cli` (CronJob `analyst`).

## How the numbers are defined

- **Share:** a niche's part of the cards of a month, averaged over the sources, so that sources
  sampled with different limits do not look like trends.
- **Trend:** slope of the share over the last six complete months divided by its mean.
- **Status:** `rising` above +5% a month; else `saturated` for the largest quarter of niches; else
  `declining` below -5%; else `flat`.
- **Gap:** a niche with at least three complaint sentences. The score is higher when complaints are
  common, come from more sources and the niche is less crowded.

Limits: names are word lists, not curated titles. Complaint sentences come from a pattern and
include some false matches. The sources are samples (popular posts), not the whole market.

## Result on the snapshot of 2026-11-28

9,251 cards gave 30 niches (9 rising, 8 saturated) and 26 gaps.

## Result on the snapshot of 2026-12-01

26,304 cards (24 months) gave 30 niches (11 rising, 7 saturated) and 30 gaps.
