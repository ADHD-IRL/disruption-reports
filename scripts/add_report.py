#!/usr/bin/env python3
"""Turn one exported report (Markdown) into a day page for the site.

Usage: python3 -I add_report.py RAW.md SITE_DIR DATE [--baseline]

DATE is YYYY-MM-DD. The page is written to SITE_DIR/_days/DATE.md.
The report's own H1 becomes the page title and the byline line under it is
dropped. Everything else, sources and citations included, is kept as is.
"""
import re
import sys
from pathlib import Path


def yaml_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def plain(s):
    s = re.sub(r'\\\[(\d+)\\\]', '', s)          # citation markers
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)  # links
    s = s.replace('**', '').replace('\\', '')
    return re.sub(r'\s+', ' ', s).strip()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    baseline = '--baseline' in sys.argv
    raw, site, date = Path(args[0]), Path(args[1]), args[2]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        sys.exit('DATE must be YYYY-MM-DD')
    lines = raw.read_text(encoding='utf-8').splitlines()

    title = None
    body = []
    for i, line in enumerate(lines):
        if title is None and line.startswith('# '):
            title = line[2:].strip()
            continue
        # Byline right under the title: "Dec 13, 2026 · @Name"
        if title is not None and not any(b.strip() for b in body) and re.match(r'^[A-Z][a-z]{2} \d{1,2}, \d{4}\s*·', line):
            continue
        body.append(line)
    while body and not body[0].strip():
        body.pop(0)
    text = '\n'.join(body).rstrip() + '\n'

    # Summary: the first plain paragraph (daily) or the exec summary's first paragraph (baseline)
    summary = ''
    for para in re.split(r'\n\s*\n', text):
        p = para.strip()
        if p and not p.startswith(('#', '|', '-', '*', '1.')) or p.startswith('**Headline'):
            if p.startswith('**Window'):
                continue
            summary = plain(p)
            break
    window = ''
    m = re.search(r'^\*\*Window(?: and scope)?:\*\*\s*(.+)$', text, re.M)
    if m:
        window = plain(m.group(1)).split('. ')[0].split(', plus ')[0].rstrip('.')
        window = window[:1].upper() + window[1:]
    m_src = re.search(r'^## [^\n]*Sources[^\n]*$(.*?)(?=^## |\Z)', text, re.M | re.S)
    sources = len(re.findall(r'^\d+\.\s+\S', m_src.group(1), re.M)) if m_src else 0
    sections = [plain(h) for h in re.findall(r'^## (.+)$', text, re.M)]

    if not title:
        import datetime
        d = datetime.date.fromisoformat(date)
        title = f"Disruption Report, {d:%A %b} {d.day}, {d.year}"
    fm = ['---',
          f'title: {yaml_str(title or date)}',
          f'date: {date}',
          f'kind: {"baseline" if baseline else "daily"}',
          f'summary: {yaml_str(summary)}',
          f'window: {yaml_str(window)}',
          f'sources: {sources}',
          f'sections: {len(sections)}',
          '---', '']
    out = site / '_days' / f'{date}.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(fm) + '\n{% raw %}\n' + text + '{% endraw %}\n', encoding='utf-8')
    print(f'{out}: {title!r}, {sources} sources, {len(sections)} sections')


if __name__ == '__main__':
    main()
