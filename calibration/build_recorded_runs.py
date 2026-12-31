#!/usr/bin/env python3
"""Turn the three recorded 2026-10-08 fallacy_catalog reviewer runs into recorded-run
files for tools/consensus_runner.py, for the PUBLIC gold passages only.

Source: grokipedia_audit (local clone /workspace/gta_repo), topics/circumcision/runs/
2026-10-08_fallacy_catalog/{flags.csv (reviewer 1), reviewer2_flags.csv, reviewer3_flags.csv}.
Those reviewers read the 58 circumcision snapshots under METHOD.md. Reviewers 2 and 3
were not fully blind (see that run's agreement_summary.md).

A reviewer row is attached to a gold passage when the row's quote and the gold
passage overlap (one contains the other, citation markers and whitespace ignored).
"""
import csv, json, re, sys
from pathlib import Path

SRC = Path('/workspace/gta_repo/topics/circumcision/runs/2026-10-08_fallacy_catalog')
FILES = {1: 'flags.csv', 2: 'reviewer2_flags.csv', 3: 'reviewer3_flags.csv'}
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/workspace/fallacy_catalog/calibration/recorded_runs_2026-10-08')
gold = [json.loads(l) for l in open('/workspace/fallacy_catalog/calibration/gold_public.jsonl')]

def norm(s):
    s = re.sub(r'\[\d+\]', ' ', s)
    s = s.replace('\u2019', "'").replace('\u201c', '"').replace('\u201d', '"')
    return re.sub(r'\s+', ' ', s).strip().lower()

snaps = {}
def snap(slug):
    if slug not in snaps:
        snaps[slug] = norm(Path(f'/workspace/gta_repo/topics/circumcision/articles/{slug}/snapshots/2026-10-01.txt').read_text())
    return snaps[slug]

mapping = []
for i, fn in FILES.items():
    rows = list(csv.DictReader(open(SRC / fn)))
    d = OUT / f'run_{i}'
    d.mkdir(parents=True, exist_ok=True)
    for g in gold:
        findings = []
        if g['source_kind'] == 'grokipedia_circumcision':
            slug = g['source'].split('/articles/')[1].split('/')[0]
            gp = norm(g['passage'])
            for r in rows:
                if r['slug'] != slug:
                    continue
                q = norm(r['quote'])
                if len(q) < 15:
                    continue
                if q in gp or gp in q:
                    findings.append({'entry_id': r['entry_id'], 'verdict': r['verdict'], 'span': r['quote'],
                                     'reviewer_reason': r['reason']})
        (d / f"{g['id']}.json").write_text(json.dumps({'findings': findings, 'recorded_from': str(SRC / fn)},
                                                     ensure_ascii=False, indent=1))
        if findings:
            mapping.append((g['id'], i, [(f['entry_id'], f['verdict']) for f in findings]))
for m in mapping:
    print(m)
print('gold public', len(gold), 'attachments', len(mapping))
