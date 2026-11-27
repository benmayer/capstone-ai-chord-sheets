# Chord model benchmark: GuitarSet

*Run 2026-11-27. 180 accompaniment clips (6 players × 5 styles × 6 songs, about 30 s each), mono mic audio, CPU (Apple Silicon). Raw results: `guitarset.csv`. Reproduce: `.venv/bin/python evaluation/run_guitarset.py`.*

| Model | Root | Maj/min | Sevenths | Run time per clip | Confidence score |
| --- | --- | --- | --- | --- | --- |
| Template baseline (no ML) | 0.65 | 0.57 | 0.45 | 0.10 s | Yes |
| madmom CNN + CRF | 0.80 | 0.76 | 0.53 | 8.86 s | No |
| madmom DeepChroma | 0.78 | 0.75 | 0.53 | 0.05 s | No |
| BTC maj/min | 0.78 | 0.75 | 0.52 | 0.09 s | Yes |
| **BTC large vocabulary** | **0.80** | **0.76** | **0.67** | **0.09 s** | **Yes** |

Scores are the share of time with the correct chord (mir_eval, as in the MIREX competition). Maj/min is scored against the lead sheet; sevenths against what the player actually played.

## Paired comparison (same 180 clips; ± is a 95% interval)

| Comparison | Maj/min | Sevenths |
| --- | --- | --- |
| BTC large vs. madmom CNN | +0.3 ± 1.6 points (tie) | **+13.7 ± 3.3 points** |
| BTC large vs. template baseline | **+19.2 ± 2.6 points** | |

## Maj/min accuracy by style

| Style | Template | madmom CNN | BTC large |
| --- | --- | --- | --- |
| Singer-songwriter | 0.82 | 0.90 | 0.90 |
| Rock | 0.77 | 0.89 | 0.88 |
| Bossa nova | 0.53 | 0.78 | 0.79 |
| Jazz | 0.40 | 0.67 | 0.67 |
| Funk | 0.34 | 0.56 | 0.58 |

## Findings

1. **Pick: BTC large vocabulary.** Ties the best model on simple chords, is clearly best on 7th chords, about 95× faster than madmom CNN, and gives a confidence score for every chord.
2. **Machine learning earns its place:** about 19 points above the no-ML baseline.
3. **Confidence is meaningful:** across clips, BTC's mean confidence correlates with its accuracy (r = 0.62), so low-confidence chords are a fair signal for "freelancer, check this one". To check at chord level next.
4. **Pop and rock are the easy case** (about 0.9), which matches the catalogue Chleo's learners want. Jazz and funk harmony is where review time will go.
5. **Limit:** GuitarSet is solo guitar. Full band mixes with vocals are harder; that's what the 10 hand-labelled Jamendo songs and the Demucs test measure.
