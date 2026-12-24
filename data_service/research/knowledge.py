"""Versioned course notes. Only an explicit audit reads the external subtitles."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'config' / 'research'
MENTORS = ('kk', 'martin')


def version(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def verify_source(root, book):
    path = root / book['source']
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != book['source_sha256']:
        raise ValueError(f"Changed course subtitles for {book['mentor']}")
    stamps = [int(h)*3600 + int(m)*60 + int(s) for h, m, s in
              re.findall(r'(?m)^(\d\d):(\d\d):(\d\d),\d+ --> ', raw.decode('utf-8-sig'))]
    for item in book['principles'] + book['cases']:
        start, end = item['seconds']
        if not any(start <= t < end for t in stamps):
            raise ValueError(f"No subtitle cues for {item['id']}")


def validate(book, name):
    ids = set()
    for group, fields in [('principles', ('teaching', 'apply', 'check', 'exception')),
                          ('cases', ('symbol', 'ref', 'scenario', 'question', 'teaching', 'review'))]:
        for item in book[group]:
            code = item['id']
            start, end = item['seconds']
            if (not code.startswith(name + '.') or code in ids or not 0 <= start < end
                    or not all(item.get(field) for field in fields)):
                raise ValueError(f'Invalid or duplicate course item {code}')
            ids.add(code)
    rules = {p['id'] for p in book['principles']}
    if {c['principle'] for c in book['cases']} != rules:
        raise ValueError('Each case must reference a principle and each principle needs a case')
    if not {'example', 'exception', 'counterexample'} <= {c['role'] for c in book['cases']}:
        raise ValueError('Missing course examples or exceptions')


def knowledge(mentor='all', mode='guide', source_root=None, *, root=ROOT):
    if mode not in ('guide', 'practice', 'review', 'verify') or mentor not in (*MENTORS, 'all'):
        raise ValueError('Unknown course selection')
    if (mode == 'verify') != (source_root is not None):
        raise ValueError('Use --source-root only with --mode verify and provide the course directory')
    prompt = (root / 'Single-stock-review.md').read_text().split('## 可直接使用的提示词\n', 1)
    if len(prompt) != 2 or '## 一条可核验的计划' not in prompt[1]:
        raise ValueError('Missing independent review prompt boundaries')
    prompt = prompt[1].split('## 一条可核验的计划', 1)[0].strip()
    books = {}
    for name in MENTORS:
        if mentor not in ('all', name):
            continue
        book = json.loads((root / 'knowledge' / (name + '.json')).read_text())
        validate(book, name)
        if mode == 'verify':
            verify_source(Path(source_root), book)
        books[name] = book
    output = dict(mode=mode, knowledge_version=version(books), prompt_version=version(prompt),
                  mentor_versions={k: version(b) for k, b in books.items()})
    if mode == 'guide':
        output.update(prompt=prompt, principles={k: b['principles'] for k, b in books.items()})
    elif mode == 'verify':
        output['verified'] = {k: dict(principles=len(b['principles']), cases=len(b['cases']))
                              for k, b in books.items()}
    else:
        exercises = []
        for book in books.values():
            for case in book['cases']:
                question = {key: case[key] for key in ('scenario', 'question')}
                item = dict(exercise=version(question), **question)
                if mode == 'review':
                    item.update(case, source=book['source'], basis=book['basis'])
                exercises.append(item)
        output.update(exercises=exercises, practice_version=version([e['exercise'] for e in exercises]))
    return output
