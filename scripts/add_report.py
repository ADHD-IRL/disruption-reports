#!/usr/bin/env python3
"""Turn one exported report (Markdown) into a day page for the site.

Usage: python3 -I add_report.py RAW.md SITE_DIR DATE [--baseline]

DATE is YYYY-MM-DD. The page is written to SITE_DIR/_days/DATE.md.
The report's own H1 becomes the page title and the byline line under it is
dropped. Everything else, sources and citations included, is kept as is.

For the news-style front page the script also pulls out:
  headline / deck  from the "**Headline:**" line (or the opening paragraph)
  lede             the opening paragraph, when it is not the headline itself
  stories          rows of the "Top ... ranked by impact" table
"""
import datetime
import re
import sys
from pathlib import Path


def yaml_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'


def plain(s):
    s = re.sub(r'\\?\[(\d+)\\?\](?!\()', '', s)      # citation markers
    s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', s)   # links
    s = s.replace('**', '').replace('\\', '')
    return re.sub(r'\s+', ' ', s).strip()


def typeset(s):
    s = re.sub(r'(^|[\s(])"', '\\1\u201c', s)
    s = s.replace('"', '\u201d')
    return s.replace("'", '\u2019')


def cap(s):
    return s[:1].upper() + s[1:]


def split_headline(text):
    """Headline and deck from one sentence or paragraph."""
    text = text.strip()
    if '; ' in text:
        head, deck = text.split('; ', 1)
    else:
        m = re.match(r'(.+?[.!?])\s+(.*)$', text)
        head, deck = (m.group(1), m.group(2)) if m else (text, '')
        if len(head) > 110 and ', and ' in head:
            head, rest = head.split(', and ', 1)
            deck = (rest + (' ' + deck if deck else '')).strip()
    head = head.rstrip('.').strip()
    deck = cap(deck.strip())
    if deck and not deck.endswith(('.', '!', '?')):
        deck += '.'
    return head, deck


def cause_class(c):
    c = c.lower()
    if c.startswith('confirmed malicious'):
        return 'malicious'
    if c.startswith('suspected'):
        return 'suspected'
    if c.startswith('non-malicious'):
        return 'benign'
    if c.startswith('unknown'):
        return 'unknown'
    return 'other'


def top_stories(text):
    m = re.search(r'^#{2,4} Top [^\n]*ranked by impact[^\n]*\n+((?:\|[^\n]*\n?)+)', text, re.M | re.I)
    if not m:
        return []
    rows = [r.strip() for r in m.group(1).strip().splitlines()]
    cells = [[c.strip() for c in re.split(r'(?<!\\)\|', r)[1:-1]] for r in rows]
    if len(cells) < 3:
        return []
    head = [plain(c).lower() for c in cells[0]]

    def col(name):
        return head.index(name) if name in head else None
    ie, idm, ic, ii = col('event'), col('domain'), col('cause'), col('impact')
    if ie is None:
        return []
    out = []
    for r in cells[2:]:
        if len(r) < len(head):
            continue
        get = lambda i: typeset(plain(r[i])) if i is not None else ''
        cause = get(ic)
        out.append({'title': get(ie), 'section': get(idm), 'cause': cause,
                    'cause_class': cause_class(cause), 'deck': cap(get(ii))})
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    baseline = '--baseline' in sys.argv
    raw, site, date = Path(args[0]), Path(args[1]), args[2]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        sys.exit('DATE must be YYYY-MM-DD')
    lines = raw.read_text(encoding='utf-8').splitlines()

    title = None
    body = []
    for line in lines:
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

    # Summary: the first plain paragraph of the report
    summary = ''
    for para in re.split(r'\n\s*\n', text):
        p = para.strip()
        if p and not p.startswith(('#', '|', '-', '*', '1.')):
            summary = plain(p)
            break

    m_head = re.search(r'^\*\*Headline:\*\*\s*(.+)$', text, re.M)
    if m_head:
        headline, deck = split_headline(plain(m_head.group(1)))
        lede = summary
    else:
        headline, deck = split_headline(summary)
        lede = ''

    window = ''
    m = re.search(r'^\*\*Window(?: and scope)?:\*\*\s*(.+)$', text, re.M)
    if m:
        window = cap(plain(m.group(1)).split('. ')[0].split(', plus ')[0].rstrip('.'))
    m_src = re.search(r'^## [^\n]*Sources[^\n]*$(.*?)(?=^## |\Z)', text, re.M | re.S)
    sources = len(re.findall(r'^\d+\.\s+\S', m_src.group(1), re.M)) if m_src else 0
    sections = [plain(h) for h in re.findall(r'^## (.+)$', text, re.M)]
    stories = top_stories(text)

    if not title:
        d = datetime.date.fromisoformat(date)
        title = f"Disruption Report, {d:%A %b} {d.day}, {d.year}"
    fm = ['---',
          f'title: {yaml_str(title)}',
          f'date: {date}',
          f'kind: {"baseline" if baseline else "daily"}',
          f'headline: {yaml_str(typeset(headline))}',
          f'deck: {yaml_str(typeset(deck))}',
          f'lede: {yaml_str(typeset(lede))}',
          f'summary: {yaml_str(typeset(summary))}',
          f'window: {yaml_str(window)}',
          f'sources: {sources}',
          f'sections: {len(sections)}',
          'stories:' if stories else 'stories: []']
    for s in stories:
        fm.append(f'  - title: {yaml_str(s["title"])}')
        for k in ('section', 'cause', 'cause_class', 'deck'):
            fm.append(f'    {k}: {yaml_str(s[k])}')
    fm += ['---', '']
    out = site / '_days' / f'{date}.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(fm) + '\n{% raw %}\n' + text + '{% endraw %}\n', encoding='utf-8')
    print(f'{out}: {headline!r} | {len(stories)} stories, {sources} sources, {len(sections)} sections')


if __name__ == '__main__':
    main()
