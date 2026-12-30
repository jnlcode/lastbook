#!/usr/bin/env python3
"""Check the draft Malaysian guides without a real library: python3 -B regional/my/check.py

Builds a throwaway catalog from my-sources.json and what content/topics already cites, copies the drafts beside the
shipped guides, and runs tools/validate_topics.py on them. It cannot tell whether a page says what a note claims.
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def cited(node):
    if isinstance(node, dict):
        if node.get('doc'):
            yield node
        node = list(node.values())
    if isinstance(node, list):
        for v in node:
            yield from cited(v)


def main():
    load = lambda p: json.loads(p.read_text(encoding='utf-8'))
    drafts = sorted((HERE / 'topics').glob('*.json'))
    sources = load(HERE / 'my-sources.json')
    new = {s['id'] for s in sources}
    known = {(i['doc'], i.get('page')) for p in (ROOT / 'content/topics').glob('*.json') for i in cited(load(p))}
    docs = {d for d, _ in known}
    errors, used = [], set()
    for p in drafts:
        for i in cited(load(p)):
            used.add(i['doc'])
            if i['doc'] not in new and i['doc'] in docs and i.get('page') and (i['doc'], i['page']) not in known:
                errors.append(f"{p.name}: {i['doc']} page {i['page']} is not cited by any shipped guide, so nobody has checked it")
            if len(i.get('note', '').split()) > 30:
                errors.append(f"{p.name}: note over 30 words: {i['label']}")
    errors += [f'{s} is listed but no guide uses it' for s in sorted(new - used)]
    with tempfile.TemporaryDirectory() as tmp:
        lib, topics = Path(tmp) / 'library-data', Path(tmp) / 'topics'
        lib.mkdir()
        shutil.copytree(ROOT / 'content/topics', topics)
        for p in drafts:
            shutil.copy(p, topics)
        catalog = sources + [{'id': d, 'kind': 'pdf', 'title': d} for d in docs - new]
        (lib / 'catalog.json').write_text(json.dumps(catalog), encoding='utf-8')
        run = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/validate_topics.py'), '--data', tmp,
                              *(str(topics / p.name) for p in drafts)])
    for e in errors:
        print('ERROR', e)
    return 1 if errors or run.returncode else 0


if __name__ == '__main__':
    sys.exit(main())
