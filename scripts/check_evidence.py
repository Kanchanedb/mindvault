"""Check the public decision record, result files and relative Markdown links offline."""
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
CASES = 'docs/case-study.md'
LOCAL = re.compile(r'\]\(([^)\s]+)\)')
PRIVATE = re.compile(r'(^|/)(portfolio|linkedin-drafts|evolution|sources|\.mindvault[^/]*)(/|$)|'
                     r'(^|/)(feed\.json|\.history\.jsonl|decisions\.md|product-evolution\..*|\.env(?:\..+)?)$')


def check_link(root, source, href):
    parts = urlsplit(href)
    if parts.scheme or parts.netloc:
        return
    path = (source.parent / unquote(parts.path)).resolve() if parts.path else source
    if not path.is_relative_to(root) or not path.exists():
        raise ValueError(f'{href} missing or outside the checkout')
    anchor = unquote(parts.fragment)
    if not anchor:
        return
    lines = path.read_text().splitlines()
    line = re.fullmatch(r'L(\d+)(?:-L(\d+))?', anchor)
    if line:
        start, end = map(int, (line[1], line[2] or line[1]))
        if not 1 <= start <= end <= len(lines):
            raise ValueError(f'{href} invalid line range')
    else:
        headings = {re.sub(r'[^\w -]', '', h.lstrip('#').lower().strip()).replace(' ', '-')
                    for h in lines if h.startswith('#')}
        if anchor not in headings:
            raise ValueError(f'{href} missing heading')


def check_cases(text):
    parts = re.split(r'^## ([0-9]{2,})\s*$', text, flags=re.M)
    numbers = parts[1::2]
    if not numbers or numbers != [f'{i:02d}' for i in range(1, len(numbers) + 1)]:
        raise ValueError('Case numbers must be unique and consecutive')
    for number, case in zip(numbers, parts[2::2]):
        if not (re.search(r'^\*\*.+\?\*\*\n\n\w', case, re.M)
                and '[Implementation](' in case and '[Test](' in case
                and re.search(r'^\*\*Result\*\* \S', case, re.M)):
            raise ValueError(f'Case {number} needs a question, decision, implementation, test and result')
    return len(numbers)


def main():
    paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    links = 0
    for name in paths:
        if PRIVATE.search(name) and name != 'next/.env.example':
            raise ValueError(f'Review local material before publishing {name}')
        if not name.endswith('.md'):
            continue
        path = ROOT / name
        for href in LOCAL.findall(path.read_text()):
            if urlsplit(href).scheme:
                continue
            try:
                check_link(ROOT, path, href)
            except ValueError as error:
                raise ValueError(f'{name} → {error}') from error
            links += 1
    cases = check_cases((ROOT / CASES).read_text())
    snapshots = sorted((ROOT / 'next/api/eval').glob('results-*.json'))
    if not snapshots:
        raise ValueError('No evaluation snapshot found')
    for snapshot in snapshots:
        results = json.loads(snapshot.read_text())
        if {r['suite'] for r in results} != {'recommendations', 'actions', 'ask'} or len(results) != 3:
            raise ValueError(f'{snapshot.name} needs the three suites')
        for run in results:
            if (run['actual'] == run['expected']) != run['passed']:
                raise ValueError(f'{snapshot.name} has an inconsistent verdict')
    print(f'Checked {cases} cases, {links} relative links and {len(snapshots)} evaluation snapshots.')


if __name__ == '__main__':
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
