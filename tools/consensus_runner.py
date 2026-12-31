#!/usr/bin/env python3
"""Consensus runner for fallacy checks.

Doctrine (IDEA_DETECTION.md): an extractor proposes an Idea IR only; the
deterministic checker (idea_detection.check) issues verdicts. This runner adds
repetition: it asks an extractor for N independent, blind extractions of each
passage, runs the checker on each, and keeps only the checker findings that
recur in at least k of the N runs.

Blindness: every run gets a fresh prompt built only from the extractor contract,
the passage id and the passage text. No run sees another run's output, any
earlier verdict, or any gold label. Each prompt's sha256 is logged so the
inputs can be audited afterwards.

Extractor sources (choose one):
  --extractor-cmd CMD   CMD runs once per (passage, run) with the prompt on
                        stdin and must print one Idea IR JSON object.
  --ollama-url URL --ollama-model NAME
                        one fresh /api/chat call per (passage, run); the seed
                        differs per run.
  --recorded DIR        replay recorded runs: DIR/run_<i>/<passage_id>.json,
                        each an Idea IR (checked here) or a verdict record
                        {"findings": [{"entry_id", "verdict", "span"}]}.
  --fixture FILE        replay fixture runs (same record shapes), for tests.

Outputs in --out: runs/<passage_id>/run_<i>.json, consensus.jsonl, summary.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from idea_detection.check import check_passage, load_catalog, load_patterns  # noqa: E402

VERDICT_RANK = {"no_issue": 0, "possible_issue": 1, "flag": 2}
NORM_VERDICT = {"flag": "flag", "possible issue": "possible_issue", "possible_issue": "possible_issue",
                "no issue": "no_issue", "no_issue": "no_issue"}
FENCE = chr(96) * 3


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_passages(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def build_prompt(contract: str, passage_id: str, passage: str) -> str:
    """Fresh prompt for one blind run. Contains no verdicts and no other runs."""
    return (contract.rstrip() + "\n\n## Passage\n\npassage_id: " + passage_id +
            "\n\n" + passage.strip() + "\n")


def parse_json_object(text: str) -> dict:
    text = text.strip()
    if text.startswith(FENCE):
        text = text[len(FENCE):]
        if text.lower().startswith("json"):
            text = text[4:]
        if text.rstrip().endswith(FENCE):
            text = text.rstrip()[:-len(FENCE)]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object in extractor output")
    return json.loads(text[start:end + 1])


def call_cmd(cmd: str, prompt: str, timeout: int) -> str:
    proc = subprocess.run(shlex.split(cmd), input=prompt, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"extractor exited {proc.returncode}: {proc.stderr[-500:]}")
    return proc.stdout


def call_ollama(url: str, model: str, prompt: str, seed: int, temperature: float, timeout: int) -> str:
    body = {"model": model, "stream": False, "format": "json",
            "messages": [{"role": "user", "content": prompt}],
            "options": {"seed": seed, "temperature": temperature}}
    req = urllib.request.Request(url.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode())
    return data["message"]["content"]


def findings_from_ir(ir: dict, passage: str, catalog: dict, patterns: list) -> list[dict]:
    ir = dict(ir)
    ir.setdefault("source_text", passage)
    report = check_passage(ir, catalog=catalog, patterns=patterns)
    if not report.get("ok", True):
        raise ValueError("checker rejected IR: " + "; ".join(report.get("errors", []))[:300])
    out = []
    for row in report.get("results", []):
        v = NORM_VERDICT.get(row.get("verdict"), row.get("verdict"))
        if v in ("flag", "possible_issue"):
            spans = row.get("span_bindings") or []
            quote = ""
            if spans and isinstance(spans[0], dict):
                quote = spans[0].get("quote", "")
            elif spans:
                quote = str(spans[0])
            out.append({"entry_id": row.get("entry_id") or row.get("id"), "verdict": v, "span": quote})
    return out


def findings_from_record(rec: dict) -> list[dict]:
    out = []
    for f in rec.get("findings", []):
        v = NORM_VERDICT.get(str(f.get("verdict", "flag")).lower(), "flag")
        if v in ("flag", "possible_issue"):
            out.append({"entry_id": f["entry_id"], "verdict": v, "span": f.get("span", "")})
    return out


def run_findings(rec: dict, passage: str, catalog, patterns) -> tuple[list[dict], str]:
    if "findings" in rec:
        return findings_from_record(rec), "verdict_record"
    return findings_from_ir(rec, passage, catalog, patterns), "idea_ir_checked"


def consensus(per_run: list[list[dict]], k: int, level: str = "flag") -> list[dict]:
    """Findings kept when the same entry id recurs in at least k runs.

    level='flag' counts only checker flags; level='any' also counts possible_issue.
    A run counts once per entry. The kept verdict is the strongest verdict seen.
    """
    n = len(per_run)
    info: dict[str, dict] = {}
    for i, run in enumerate(per_run):
        for f in run:
            if level == "flag" and f["verdict"] != "flag":
                continue
            d = info.setdefault(f["entry_id"], {"runs": set(), "verdicts": []})
            d["runs"].add(i)
            d["verdicts"].append(f["verdict"])
    kept = []
    for eid, d in info.items():
        if len(d["runs"]) >= k:
            kept.append({"entry_id": eid, "runs": sorted(r + 1 for r in d["runs"]),
                         "count": len(d["runs"]), "n": n,
                         "verdict": max(d["verdicts"], key=lambda v: VERDICT_RANK.get(v, 0))})
    return sorted(kept, key=lambda x: (-x["count"], x["entry_id"]))


def screen(kept_flags: list[dict], kept_any: list[dict], block_k: int, quarantine_k: int) -> str:
    """Screening decision for one passage.

    block: a flag recurs in >= block_k runs.
    quarantine: a flag recurs in >= quarantine_k runs, or a possible_issue recurs in >= block_k runs.
    pass: otherwise.
    """
    if any(f["verdict"] == "flag" and f["count"] >= block_k for f in kept_flags):
        return "block"
    if any(f["verdict"] == "flag" and f["count"] >= quarantine_k for f in kept_flags):
        return "quarantine"
    if any(f["count"] >= block_k for f in kept_any):
        return "quarantine"
    return "pass"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("passages", type=Path, help="JSONL with id and passage")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("-n", "--runs", type=int, default=5)
    ap.add_argument("-k", type=int, default=None, help="keep findings in >= k runs (default: majority)")
    ap.add_argument("--extractor-cmd")
    ap.add_argument("--ollama-url")
    ap.add_argument("--ollama-model")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--recorded", type=Path)
    ap.add_argument("--fixture", type=Path)
    ap.add_argument("--contract", type=Path, default=ROOT / "idea_detection" / "EXTRACTOR_PROMPT.md")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--block-k", type=int, default=None)
    ap.add_argument("--quarantine-k", type=int, default=None)
    ap.add_argument("--write-prompts", action="store_true", help="also save each run's prompt")
    a = ap.parse_args(argv)

    modes = [bool(a.extractor_cmd), bool(a.ollama_url), bool(a.recorded), bool(a.fixture)]
    if sum(modes) != 1:
        ap.error("choose exactly one of --extractor-cmd, --ollama-url, --recorded, --fixture")
    if a.ollama_url and not a.ollama_model:
        ap.error("--ollama-url needs --ollama-model")
    n = a.runs
    k = a.k if a.k is not None else n // 2 + 1
    if not (1 <= k <= n):
        ap.error("k must be between 1 and n")
    block_k = a.block_k or k
    quarantine_k = a.quarantine_k or max(1, block_k - 1)

    passages = load_passages(a.passages)
    catalog, patterns = load_catalog(), load_patterns()
    contract = a.contract.read_text(encoding="utf-8")
    a.out.mkdir(parents=True, exist_ok=True)
    fixture = json.loads(a.fixture.read_text(encoding="utf-8")) if a.fixture else None
    source = ("extractor_cmd" if a.extractor_cmd else "ollama" if a.ollama_url else
              "recorded" if a.recorded else "fixture")

    results = []
    for p in passages:
        pid, text = p["id"], p["passage"]
        per_run, log = [], []
        for i in range(1, n + 1):
            prompt = build_prompt(contract, pid, text)
            entry = {"run": i, "prompt_sha256": sha(prompt)}
            try:
                if a.recorded:
                    rec = json.loads((a.recorded / ("run_%d" % i) / (pid + ".json")).read_text(encoding="utf-8"))
                elif fixture is not None:
                    rec = fixture[pid][str(i)]
                elif a.extractor_cmd:
                    rec = parse_json_object(call_cmd(a.extractor_cmd, prompt, a.timeout))
                else:
                    rec = parse_json_object(call_ollama(a.ollama_url, a.ollama_model, prompt,
                                                        a.seed + i, a.temperature, a.timeout))
                found, kind = run_findings(rec, text, catalog, patterns)
                entry.update(ok=True, kind=kind)
            except Exception as exc:  # a failed run is recorded, never silently dropped
                rec, found = None, []
                entry.update(ok=False, error=str(exc)[:300])
            d = a.out / "runs" / pid
            d.mkdir(parents=True, exist_ok=True)
            (d / ("run_%d.json" % i)).write_text(json.dumps({"log": entry, "record": rec, "findings": found},
                                                           ensure_ascii=False, indent=1), encoding="utf-8")
            if a.write_prompts:
                (d / ("run_%d.prompt.txt" % i)).write_text(prompt, encoding="utf-8")
            per_run.append(found)
            log.append(entry)
        kept_flags = consensus(per_run, k, "flag")
        kept_any = consensus(per_run, k, "any")
        results.append({"id": pid, "n": n, "k": k, "runs_ok": sum(1 for e in log if e["ok"]),
                        "per_run": per_run, "kept_flags": kept_flags, "kept_any": kept_any,
                        "screen": screen(kept_flags, kept_any, block_k, quarantine_k), "log": log})

    with (a.out / "consensus.jsonl").open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {"source": source, "n": n, "k": k, "block_k": block_k, "quarantine_k": quarantine_k,
               "passages": len(results),
               "failed_runs": sum(1 for r in results for e in r["log"] if not e["ok"]),
               "screen": {s: sum(1 for r in results if r["screen"] == s) for s in ("block", "quarantine", "pass")}}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
