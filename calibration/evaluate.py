#!/usr/bin/env python3
"""Measure single-run and consensus behaviour against the gold set.

Reads consensus.jsonl files written by tools/consensus_runner.py (one per run
source) and the gold labels, and writes metrics JSON plus a markdown table.

Definitions (passage level):
  positive prediction: the run (or the consensus) reports at least one 'flag'.
  gold positive: gold verdict == 'fallacy'.
  false positive: predicted positive but gold verdict is not 'fallacy'.
  FP rate: false positives / gold non-fallacy passages.
  recall: gold fallacy passages predicted positive / gold fallacy passages.
Consensus at k of N: a passage is positive when some entry id is flagged in at
least k of the N runs (entry-level matching, as in the runner). A passage-level
variant counts runs that flagged the passage under any entry.

Individual-flag recurrence: pool the flags of all runs; a flag (run, passage,
entry) recurs when another run flags the same passage. Reported two ways:
same entry id, and any entry (passage level). Also the share of flags that
recur in a majority of the other runs.
"""
from __future__ import annotations

import argparse
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def flags_of(run, level):
    return {f["entry_id"] for f in run if level == "any" or f["verdict"] == "flag"}


def positive_single(run, level):
    return bool(flags_of(run, level))


def consensus_positive(per_run, k, level, match):
    if match == "entry":
        c = Counter()
        for run in per_run:
            for e in flags_of(run, level):
                c[e] += 1
        return any(v >= k for v in c.values())
    return sum(1 for run in per_run if positive_single(run, level)) >= k


def rate(num, den):
    return None if den == 0 else round(num / den, 4)


def fmt(x):
    return "n/a" if x is None else f"{x:.1%}"


def score(preds: dict, gold: dict, ids):
    pos = [i for i in ids if gold[i]["verdict"] == "fallacy"]
    neg = [i for i in ids if gold[i]["verdict"] != "fallacy"]
    clean = [i for i in ids if gold[i]["verdict"] == "clean"]
    poss = [i for i in ids if gold[i]["verdict"] == "possible_issue"]
    look = [i for i in ids if gold[i]["category"] == "lookalike"]
    tp = sum(preds[i] for i in pos)
    fp = sum(preds[i] for i in neg)
    return {
        "n": len(ids), "gold_fallacy": len(pos), "gold_not_fallacy": len(neg),
        "tp": tp, "fp": fp,
        "fp_rate": rate(fp, len(neg)),
        "recall": rate(tp, len(pos)),
        "precision": rate(tp, tp + fp),
        "fp_on_clean": sum(preds[i] for i in clean), "n_clean": len(clean),
        "fp_on_possible_issue": sum(preds[i] for i in poss), "n_possible_issue": len(poss),
        "fp_on_lookalike": sum(preds[i] for i in look), "n_lookalike": len(look),
        "flagged_ids": sorted(i for i in ids if preds[i]),
    }


def recurrence(per_passage_runs: dict, level: str):
    """per_passage_runs: id -> list of runs (each a list of findings)."""
    total = 0
    same_entry = 0
    any_entry = 0
    majority_same = 0
    per_entry = defaultdict(lambda: [0, 0])
    for pid, runs in per_passage_runs.items():
        n = len(runs)
        for i, run in enumerate(runs):
            for e in flags_of(run, level):
                total += 1
                others_same = sum(1 for j, r in enumerate(runs) if j != i and e in flags_of(r, level))
                others_any = sum(1 for j, r in enumerate(runs) if j != i and flags_of(r, level))
                per_entry[e][0] += 1
                if others_same:
                    same_entry += 1
                    per_entry[e][1] += 1
                if others_any:
                    any_entry += 1
                if others_same >= (n - 1) / 2:
                    majority_same += 1
    return {"flags_total": total,
            "recur_same_entry_in_another_run": same_entry, "rate_same_entry": rate(same_entry, total),
            "recur_any_entry_in_another_run": any_entry, "rate_any_entry": rate(any_entry, total),
            "same_entry_in_majority_of_other_runs": majority_same, "rate_majority": rate(majority_same, total),
            "by_entry": {e: {"flags": v[0], "recur_same_entry": v[1]} for e, v in sorted(per_entry.items())}}


def pairwise_recurrence(per_passage_runs: dict, level: str):
    out = {}
    n = len(next(iter(per_passage_runs.values())))
    for a, b in itertools.permutations(range(n), 2):
        tot = rec_same = rec_any = 0
        for pid, runs in per_passage_runs.items():
            for e in flags_of(runs[a], level):
                tot += 1
                rec_same += e in flags_of(runs[b], level)
                rec_any += bool(flags_of(runs[b], level))
        out[f"run{a+1}->run{b+1}"] = {"flags_in_first": tot, "same_entry_in_second": rec_same,
                                     "passage_flagged_in_second": rec_any,
                                     "rate_same_entry": rate(rec_same, tot), "rate_passage": rate(rec_any, tot)}
    return out


def evaluate(gold_rows, consensus_rows, label):
    gold = {g["id"]: g for g in gold_rows}
    cons = {c["id"]: c for c in consensus_rows}
    ids = [g["id"] for g in gold_rows if g["id"] in cons]
    n = cons[ids[0]]["n"] if ids else 0
    runs = {i: [cons[i]["per_run"]] for i in ids}
    per = {i: cons[i]["per_run"] for i in ids}
    res = {"label": label, "n_runs": n, "passages": len(ids),
           "gold_makeup": dict(Counter(gold[i]["verdict"] for i in ids)),
           "category_makeup": dict(Counter(gold[i]["category"] for i in ids))}
    for level in ("flag", "any"):
        L = {}
        singles = []
        for r in range(n):
            preds = {i: positive_single(per[i][r], level) for i in ids}
            s = score(preds, gold, ids)
            s["run"] = r + 1
            singles.append(s)
        L["single_runs"] = singles
        L["single_mean_fp_rate"] = rate(sum(s["fp"] for s in singles), sum(s["gold_not_fallacy"] for s in singles))
        L["single_mean_recall"] = rate(sum(s["tp"] for s in singles), sum(s["gold_fallacy"] for s in singles))
        L["consensus"] = {}
        for match in ("entry", "passage"):
            for k in range(1, n + 1):
                preds = {i: consensus_positive(per[i], k, level, match) for i in ids}
                L["consensus"][f"{match}_k{k}_of_{n}"] = score(preds, gold, ids)
        L["recurrence"] = recurrence(per, level)
        L["pairwise_recurrence"] = pairwise_recurrence(per, level)
        # per category
        cats = {}
        for cat in sorted({gold[i]["category"] for i in ids}):
            sub = [i for i in ids if gold[i]["category"] == cat]
            cats[cat] = {"n": len(sub),
                         "single_flag_rate_mean": rate(sum(positive_single(per[i][r], level) for i in sub for r in range(n)), len(sub) * n),
                         **{f"consensus_entry_k{k}": sum(consensus_positive(per[i], k, level, "entry") for i in sub) for k in range(1, n + 1)}}
        L["by_category"] = cats
        # per gold entry (recall by entry)
        ents = {}
        for i in ids:
            if gold[i]["verdict"] == "fallacy":
                for e in gold[i]["entry_ids"] or ["(none)"]:
                    ents.setdefault(e, []).append(i)
        L["recall_by_gold_entry"] = {e: {"n": len(sub),
                                         "single_mean": rate(sum(positive_single(per[i][r], level) for i in sub for r in range(n)), len(sub) * n),
                                         **{f"k{k}": sum(consensus_positive(per[i], k, level, "entry") for i in sub) for k in range(1, n + 1)}}
                                     for e, sub in sorted(ents.items())}
        # entry agreement: of true-positive passage flags, did the run name a gold entry?
        agree = [0, 0]
        for i in ids:
            if gold[i]["verdict"] != "fallacy":
                continue
            for r in range(n):
                fl = flags_of(per[i][r], level)
                if fl:
                    agree[1] += 1
                    agree[0] += bool(fl & set(gold[i]["entry_ids"]))
        L["tp_entry_name_agreement"] = {"same_entry": agree[0], "tp_run_passage_pairs": agree[1]}
        res[level] = L
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", action="append", required=True)
    ap.add_argument("--consensus", action="append", required=True, help="label=path")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    gold_rows = []
    for g in a.gold:
        gold_rows += load_jsonl(g)
    out = {}
    for c in a.consensus:
        label, path = c.split("=", 1)
        out[label] = evaluate(gold_rows, load_jsonl(path), label)
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for label, res in out.items():
        print("==", label, "runs", res["n_runs"], "passages", res["passages"], res["gold_makeup"])
        for level in ("flag", "any"):
            L = res[level]
            print(f" level={level} single mean FP {fmt(L['single_mean_fp_rate'])} recall {fmt(L['single_mean_recall'])}")
            for s in L["single_runs"]:
                print(f"   run{s['run']}: FP {s['fp']}/{s['gold_not_fallacy']} ({fmt(s['fp_rate'])}) recall {s['tp']}/{s['gold_fallacy']} ({fmt(s['recall'])}) precision {fmt(s['precision'])}")
            for key, s in L["consensus"].items():
                print(f"   {key}: FP {s['fp']}/{s['gold_not_fallacy']} ({fmt(s['fp_rate'])}) recall {s['tp']}/{s['gold_fallacy']} ({fmt(s['recall'])}) precision {fmt(s['precision'])} flagged={','.join(s['flagged_ids'])}")
            r = L["recurrence"]
            print(f"   recurrence: flags {r['flags_total']} same-entry {r['recur_same_entry_in_another_run']} ({fmt(r['rate_same_entry'])}) any-entry {r['recur_any_entry_in_another_run']} ({fmt(r['rate_any_entry'])})")
            print("   by category:", json.dumps(L["by_category"]))
            print("   recall by entry:", json.dumps(L["recall_by_gold_entry"]))
            print("   tp name agreement:", L["tp_entry_name_agreement"])


if __name__ == "__main__":
    main()
