# Calibration: gold set, consensus runner, measured rates

This folder supports one question: can repeated blind checks make the fallacy
checker reliable enough to screen answers that indexter receives from the
receptionist before those answers become training data?

**Status of the labels.** Every gold label here is **model-adjudicated** under
the frozen [METHOD.md](../METHOD.md). None is a human label. Fifteen passages
(10 public, 5 private) are marked `spot_check: true` for Jason to review; the
list itself is kept outside the repo because it includes private passages.

**Privacy.** Only public Grokipedia passages are in this folder. The 20
receptionist passages are private and are stored outside the repository.

## Files

| File | What it is |
|---|---|
| `gold_public.jsonl` | 62 public Grokipedia passages (56 from the circumcision articles, 6 from Spinoza), each with source path, source sha256, passage, span, category, verdict, entry ids, and a one-line reason |
| `recorded_runs_2026-10-08/` | The three recorded 2026-10-08 fallacy_catalog reviewer runs (`flags.csv`, `reviewer2_flags.csv`, `reviewer3_flags.csv` in grokipedia_audit), mapped onto the public gold passages |
| `../tools/consensus_runner.py` | The consensus runner |
| `evaluate.py` | Computes the rates below from runner output and gold labels |
| `results/` | Runner output and `metrics_public_recorded.json` |
| `REPORT.md` | The calibration report |

## Gold fields

- `category`: `clean` (no fallacy resemblance intended), `fallacy` (a true fallacy was the candidate), `lookalike` (legitimate or borderline reasoning that resembles a fallacy).
- `verdict`: `fallacy`, `possible_issue`, `clean`, or `possibly_fabricated_detail`. No passage was labeled `possibly_fabricated_detail`: checking background claims against sources was outside this pass.
- `entry_ids`: catalog entries that apply, or that were checked for a look-alike or possible issue.
- `reason`: why each condition is or is not met, after reading the passage in its strongest reasonable form.

## Reproducing

~~~
python3 tools/consensus_runner.py calibration/gold_public.jsonl --recorded calibration/recorded_runs_2026-10-08 -n 3 -k 2 --out calibration/results/recorded_public_n3
python3 calibration/evaluate.py --gold calibration/gold_public.jsonl --consensus recorded_n3=calibration/results/recorded_public_n3/consensus.jsonl --out calibration/results/metrics_public_recorded.json
python3 -m unittest tests/calibration/test_consensus_runner.py
~~~

Live blind runs need an extractor. Use `--extractor-cmd` or `--ollama-url/--ollama-model` with `-n 5`.
