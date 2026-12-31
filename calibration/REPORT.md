# Calibration report: fallacy checker false positives

Date: 2026-12-31 (PT). Catalog: `neuresthetics/fallacy_catalog` main `1bfbd61`. METHOD.md was not edited.

## What was measured, and what was not

- **Gold labels are model-adjudicated**, not human labels. They follow the frozen METHOD.md: strongest reasonable reading first, a fallacy only when every condition of the entry is met and no look-alike applies, otherwise `possible_issue`.
- **No independent model was available on this machine for live blind runs.** There is no Ollama server on this box (`127.0.0.1:11434` did not answer), and the earlier idea_detection extractor (`extract_idea_irs.py`) is regex-based and deterministic. So **no new 5-run blind model measurement exists**, and **k = 2, 3, 4, 5 of 5 from independent model runs is not reported**.
- The consensus numbers below come from **recorded runs**: the three 2026-10-08 fallacy_catalog reviewer runs over the 58 circumcision snapshots, mapped onto the public gold passages. They are METHOD-based model judgments. Reviewer 1 was fully uninfluenced; reviewers 2 and 3 were told not to open the others' files but their instructions came from a conversation that had discussed earlier results, so they were not fully blind (see that run's `agreement_summary.md`). Only **3** recorded runs exist, so consensus is reported at **k of 3**.
- The deterministic regex extractor was run 5 times through the runner as a baseline. All 5 runs were identical, as expected for deterministic code, so it says nothing about consensus.

## Gold set

| Part | Passages | clean (category) | fallacy (category) | look-alike (category) |
|---|---:|---:|---:|---:|
| Public: Grokipedia circumcision snapshots (2026-10-01) | 56 | 7 | 11 | 38 |
| Public: Grokipedia Spinoza snapshot (2026-12-12) | 6 | 6 | 0 | 0 |
| Private: receptionist answers (4 saved replies) | 20 | 13 | 0 | 7 |
| **Total** | **82** | **26** | **11** | **45** |

By verdict, all 82: 11 `fallacy`, 24 `possible_issue`, 47 `clean`, 0 `possibly_fabricated_detail`.

The receptionist answers are mostly technical exposition, and none of the 20 sampled passages met every condition of an entry. That limits what the private part says about false positives on receptionist text: it contains no true fallacies.

Selection caveat: many public passages were chosen from sentences that earlier reviewers had flagged, so look-alikes are over-represented compared with running text. Rates below describe this gold set, not a random sample of Grokipedia or receptionist answers.

## Measured rates: recorded reviewer runs, public gold (62 passages)

A passage counts as predicted positive when a run reports at least one **flag**. A false positive is a predicted positive on a passage whose gold verdict is not `fallacy` (gold `clean` or `possible_issue`). FP rate = false positives / 51 non-fallacy passages. Recall = gold fallacy passages caught / 11.

Consensus matches on **entry id**: the same entry must be flagged in at least k runs. The passage-level variant counts runs that flagged the passage under any entry.

| Setting | FP | FP rate | Recall | Precision |
|---|---:|---:|---:|---:|
| Reviewer 1, single run | 29/51 | 56.9% | 10/11 (90.9%) | 25.6% |
| Reviewer 2, single run | 5/51 | 9.8% | 3/11 (27.3%) | 37.5% |
| Reviewer 3, single run | 18/51 | 35.3% | 9/11 (81.8%) | 33.3% |
| **Single run, mean** | 52/153 | **34.0%** | **66.7%** | |
| Consensus, same entry, k=1 of 3 | 32/51 | 62.7% | 11/11 (100%) | 25.6% |
| Consensus, same entry, k=2 of 3 | 12/51 | 23.5% | 7/11 (63.6%) | 36.8% |
| Consensus, same entry, k=3 of 3 | 3/51 | 5.9% | 2/11 (18.2%) | 40.0% |
| Consensus, any entry, k=2 of 3 | 16/51 | 31.4% | 9/11 (81.8%) | 36.0% |
| Consensus, any entry, k=3 of 3 | 4/51 | 7.8% | 2/11 (18.2%) | 33.3% |

Counting `possible_issue` as a positive prediction raises both errors' visibility: single-run mean FP rate 56.2% and recall 90.9%; same-entry k=2 of 3 FP 51.0% and recall 100%; k=3 of 3 FP 13.7% and recall 54.5%.

### Where the false positives are (flag level)

| Gold group | n | Single-run flag rate, mean | Same-entry k=2 of 3 | Same-entry k=3 of 3 |
|---|---:|---:|---:|---:|
| Category clean | 13 | 2.6% | 0 | 0 |
| Category look-alike | 38 | 44.7% | 12 | 3 |
| Gold verdict clean | 27 | run 1: 8, run 2: 0, run 3: 5 | 1 | 0 |
| Gold verdict possible_issue | 24 | run 1: 21, run 2: 5, run 3: 13 | 11 | 3 |

Almost all false positives are look-alikes or passages labeled `possible_issue`. Plain clean passages are rarely flagged, and never by a 2-of-3 consensus.

### By gold entry (recall, flag level)

| Gold entry | n | Single-run mean | k=2 of 3 | k=3 of 3 |
|---|---:|---:|---:|---:|
| non-sequitur | 7 | 66.7% | 4/7 | 2/7 |
| appeal-to-tradition | 1 | 66.7% | 1/1 | 0/1 |
| argument-from-silence | 1 | 66.7% | 0/1 | 0/1 |
| inconsistency | 1 | 66.7% | 1/1 | 0/1 |
| irrelevant-conclusion | 1 | 66.7% | 1/1 | 0/1 |

Each entry other than non-sequitur has one passage, so those rows are anecdotes. When a run flagged a gold fallacy passage, it named a gold entry in 18 of 22 run-passage pairs.

## Individual-flag recurrence

Of the 74 flags the three recorded runs placed on public gold passages, 43 (58.1%) recur with the same entry id in at least one other run, and 56 (75.7%) recur at passage level under any entry.

Pairwise, same entry, share of the first run's flags found again in the second:

| Pair | Rate |
|---|---:|
| Reviewer 1 -> reviewer 2 | 17.9% |
| Reviewer 1 -> reviewer 3 | 41.0% |
| Reviewer 2 -> reviewer 1 | 87.5% |
| Reviewer 2 -> reviewer 3 | 75.0% |
| Reviewer 3 -> reviewer 1 | 59.3% |
| Reviewer 3 -> reviewer 2 | 22.2% |

Earlier Grokipedia blind reruns reported 44–60% recurrence (run 2 reproduced 44% of run 1's flagged sentences; run 3 reproduced 60% of run 2's flagged sentences on the 24 title-match articles). Those figures compare whole-article sentence flags. The 58.1% here is in the same range, but it is measured on a gold set enriched with previously flagged sentences and on only the passages in that set, so it is a comparison, not a replication.

## Deterministic baseline (regex extractor + checker, 5 identical runs, all 82 passages)

- Flags: 0 on every passage. FP rate 0%, recall 0%.
- Flag or possible_issue: possible-issue leads on 15 passages, 14 of them gold non-fallacy (FP 19.7%) and 1 gold fallacy (recall 9.1%). No receptionist passage drew a lead.
- Because the extractor is deterministic, consensus across its 5 runs changes nothing (recurrence 100%).

## Recommended screening threshold

Recommendation, based on the recorded 3-run numbers: **run 3 blind checks per answer; quarantine when the same entry is flagged in at least 2 of 3 runs; do not auto-block on flags alone; pass otherwise, but send gold-style `possible_issue` recurrences to the quarantine queue only if review capacity allows.**

On the public gold set, holding (quarantine) when a flag recurs in 2 of 3 runs:

| Policy | Gold fallacies held | Gold fallacies passed | Non-fallacy passages held |
|---|---:|---:|---:|
| Single run: any flag holds (mean of 3 runs) | 7.3/11 | 3.7/11 | 17.3/51 |
| 3 runs: hold if a flag recurs in >= 2 of 3 (same entry) | 7/11 | 4/11 | 12/51 |
| 3 runs: hold if any run flags (k >= 1) | 11/11 | 0/11 | 32/51 |

Trade-off: requiring 2 of 3 cuts held non-fallacy passages from 17.3 to 12 (of 51) compared with a single run, and keeps the same share of gold fallacies (about 64%). It still lets about 4 of 11 gold fallacies through, and still holds about a quarter of non-fallacy passages, mostly look-alikes. Unanimity (3 of 3) drops false positives to 5.9% but catches only 2 of 11 fallacies, so it is too strict for screening training data. Holding on any single flag catches every gold fallacy but holds 32 of 51 non-fallacy passages.

For receptionist answers headed for training data, a missed fallacy costs more than an extra review, so quarantined answers should go to review rather than be dropped, and passed answers are not certified clean. Treat the threshold as provisional: it rests on 3 recorded runs that were not fully blind, 11 gold fallacies, and model-adjudicated labels. Re-measure with 5 live blind runs from a model extractor before relying on it, and have Jason spot-check the 15 marked passages.

## Not done

- No live 5-run blind model runs: no model endpoint is available here.
- The private receptionist set has no recorded reviewer runs, so no consensus rates are reported for it.
- Background-knowledge checks against sources were not done, so no `possibly_fabricated_detail` labels were assigned.
