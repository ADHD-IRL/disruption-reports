#!/usr/bin/env python3
"""Turn one exported report (Markdown) into a day page for the site.

Usage: python3 -I add_report.py RAW.md SITE_DIR DATE[-suffix] [--baseline | --kind update|evening|night] [--time 'HH:MM:SS -0600'] [--no-lead] [--posted 'YYYY-MM-DD HH:MM:SS -0600']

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


def top_stories_list(text):
    """Top items written as a numbered list: 1. **Title.** What happened. Cause: x."""
    m = re.search(r'^#{2,4} Top [^\n]*ranked[^\n]*\n+((?:\d+\\?\.\s[^\n]*\n?)+)', text, re.M | re.I)
    if not m:
        return []
    out = []
    for item in re.findall(r'^\d+\\?\.\s+(.*)$', m.group(1), re.M):
        t = re.match(r'\*\*(.+?)\*\*\s*(.*)$', item)
        if not t:
            continue
        title = plain(t.group(1)).rstrip('.')
        rest = plain(t.group(2))
        cause = ''
        c = re.search(r'\bCause:\s*([^.]*(?:\([^)]*\))?[^.]*)\.?', rest)
        if c:
            cause = c.group(1).strip()
            rest = (rest[:c.start()] + rest[c.end():]).strip()
        sents = re.split(r'(?<=[.!?])\s+', rest)
        deck = ' '.join(sents[:2]).strip()
        dm = re.search(r'\(([^()]*\d{1,2}[^()]*)\)$', title)
        out.append({'title': typeset(title), 'section': '', 'cause': typeset(cap(cause)),
                    'cause_class': cause_class(cause) if cause else 'other', 'deck': typeset(cap(deck))})
    return out


def top_stories(text):
    m = re.search(r'^#{2,4} Top [^\n]*ranked by impact[^\n]*\n+((?:\|[^\n]*\n?)+)', text, re.M | re.I)
    if not m:
        return top_stories_list(text)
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



# ---------------------------------------------------------------- glossary
# Plain-English help for readers: the first time a technical term appears in
# a report, acronyms get spelled out in brackets and other terms get a tap-to-
# read definition. A "Key terms" section listing them goes before Sources.

def load_glossary():
    path = Path(__file__).resolve().parent / 'glossary.tsv'
    entries = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        kind, match, label, short, defn = line.split('\t')
        pats, flags = [], 0
        for alt in match.split(';'):
            if alt.startswith('re:'):
                pats.append(alt[3:])
            elif kind == 'acr':
                pats.append(r'(?<![\w.\-/])' + re.escape(alt) + r's?(?![\w\-/])')
            else:
                pats.append(r'(?<![\w\-])' + re.escape(alt) + r'(?:s|es|ed|d)?(?![\w\-])')
                flags = re.I
        entries.append({'kind': kind, 'label': label, 'short': short, 'def': defn,
                        'slug': 't-' + re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-'),
                        're': re.compile('|'.join(f'(?:{p})' for p in pats), flags)})
    return entries


PROTECT = re.compile(r'\[[^\]]*\]\([^)]*\)|https?://\S+|`[^`]*`|<[^>]+>|\\?\[\d+\\?\]')


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def gloss_line(line, entries, used, html=True):
    """Explain the first use of each glossary term found in this line."""
    shield = [m.span() for m in PROTECT.finditer(line)]
    hits = []
    for e in entries:
        if e['slug'] in used:
            continue
        for m in e['re'].finditer(line):
            a, b = m.span()
            if any(x < b and a < y for x, y in shield) or any(x < b and a < y for x, y, _, _ in hits):
                continue
            word = line[a:b]
            new = None
            if e['kind'] == 'acr':
                before, after = line[:a].rstrip(), line[b:]
                if re.match(r"['\u2019]s\b", after):
                    continue          # "SSA's": explain a later use instead
                inside = line[:a].count('(') > line[:a].count(')')
                if inside and html and not before.endswith('(') and e['short'].lower() not in line.lower():
                    # Already inside brackets: a second pair reads badly, so make it a tap-to-read term
                    d = cap(e['short']) + '. ' + e['def']
                    new = f'<dfn class="term" tabindex="0" data-def="{esc(d)}">{word}</dfn>'
                elif not inside and not (before.endswith('(') or after.startswith((' (', '(')) or e['short'].lower() in line.lower()):
                    short = e['short']
                    if word.endswith('s') and not e['label'].endswith('s') and ',' not in short and not short.endswith('s'):
                        short += 's'
                    new = f"{word} ({short})"
            elif html:
                new = f'<dfn class="term" tabindex="0" data-def="{esc(e["def"])}">{word}</dfn>'
            hits.append((a, b, e, new))
            used[e['slug']] = e
            break
    for a, b, e, new in sorted(hits, key=lambda h: -h[0]):
        if new:
            line = line[:a] + new + line[b:]
    return line


def gloss_body(text, entries):
    """Annotate first uses and add a Key terms section before Sources.

    A report that already explains its terms and ends with its own Key terms
    list is left as written."""
    own = re.search(r'^## Key terms.*?(?=^## |\Z)', text, re.M | re.S | re.I)
    if own:
        return text, len(re.findall(r'^\s*[-*]\s+\*\*', own.group(0), re.M))
    used = {}
    out, mode = [], 'body'
    own_key_terms = False
    for line in text.split('\n'):
        if line.startswith('#'):
            h = line.lstrip('#').strip().lower()
            if line.startswith('## ') and 'sources' in h:
                mode = 'sources'
            elif line.startswith('## ') and h.startswith('key terms'):
                mode, own_key_terms = 'own', True
            elif line.startswith('## ') and mode != 'sources':
                mode = 'body'
            out.append(line)
            continue
        if mode == 'body' and not re.match(r'^\|[\s:|-]+\|?\s*$', line):
            line = gloss_line(line, entries, used)
        out.append(line)
    text = '\n'.join(out)
    if used and not own_key_terms:
        items = []
        for e in used.values():
            name = f"{e['label']} ({e['short']})" if e['kind'] == 'acr' else cap(e['label'])
            items.append(f"- <span id=\"{e['slug']}\"></span>**{name}:** {e['def']}")
        block = ('## Key terms\n\nPlain-English meanings of the technical terms used in this edition.\n\n'
                 + '\n'.join(items) + '\n\n')
        m = re.search(r'^## [^\n]*Sources[^\n]*$', text, re.M)
        text = text[:m.start()] + block + text[m.start():] if m else text.rstrip() + '\n\n' + block
    return text, len(used)


def story_terms(story, entries):
    seen, out = set(), []
    blob = f"{story['title']} {story['deck']}"
    for e in entries:
        if e['slug'] not in seen and e['re'].search(blob) and e['label'] != 'patch':
            seen.add(e['slug'])
            out.append(f"{e['label']}: {e['short']}")
    return out[:4]


def write_glossary_page(site, entries):
    rows = sorted(entries, key=lambda e: e['label'].lower())
    lines = ['---', 'layout: default', 'title: "Glossary"', 'permalink: /glossary/', '---', '',
             '<article class="wrap article glossary-page">',
             '<header class="art-head"><p class="kicker"><span class="kicker-tag">Reference</span></p>',
             '<h1 class="art-hed">Glossary</h1>',
             '<p class="dek">Plain-English meanings of the technical terms and acronyms used in these reports.</p></header>',
             '<dl class="glossary">']
    for e in rows:
        name = f"{e['label']}" + (f" <span class=\"gl-exp\">{esc(e['short'])}</span>" if e['kind'] == 'acr' else '')
        lines.append(f'<dt id="{e["slug"]}">{name}</dt><dd>{esc(e["def"])}</dd>')
    lines += ['</dl>', '</article>', '']
    (site / 'glossary.html').write_text('\n'.join(lines), encoding='utf-8')


def guess_section(title, text):
    """Name of the report section whose sub-heading best matches a story."""
    words = lambda x: {w for w in re.findall(r'[a-z]{4,}', x.lower())}
    want = words(title)
    best, score, h2 = '', 0, ''
    for line in text.splitlines():
        if line.startswith('## '):
            h2 = re.sub(r'^[\d\\.\s]+', '', plain(line[3:]))
        elif line.startswith('### ') and h2 and not h2.lower().startswith(('executive', 'key terms', 'sources')):
            n = len(want & words(line))
            if n > score:
                best, score = h2, n
    return typeset(best)


def main():
    argv = sys.argv[1:]
    opts = {}
    for flag in ('--kind', '--time', '--posted'):
        if flag in argv:
            i = argv.index(flag)
            opts[flag] = argv[i + 1]
            del argv[i:i + 2]
    args = [a for a in argv if not a.startswith('--')]
    kind = 'baseline' if '--baseline' in argv else opts.get('--kind', 'daily')
    raw, site, slug = Path(args[0]), Path(args[1]), args[2]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}(-[a-z0-9]+)?', slug):
        sys.exit('DATE must be YYYY-MM-DD, optionally with a suffix such as -update')
    date = slug[:10]
    stamp = f"{date} {opts['--time']}" if '--time' in opts else date
    if '--posted' in opts:
        posted = opts['--posted']
    else:
        from zoneinfo import ZoneInfo
        posted = datetime.datetime.now(ZoneInfo('America/Chicago')).strftime('%Y-%m-%d %H:%M:%S %z')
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
        if p and not p.startswith(('#', '|', '-', '*', '1.')) and not re.match(r'This (edition|report|update) (rewrites|is a|restates)', p):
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

    glossary = load_glossary()
    own_terms = bool(re.search(r'^## Key terms', text, re.M | re.I))
    for st in stories:
        st['terms'] = [] if own_terms else story_terms(st, glossary)
        if not st['section']:
            st['section'] = guess_section(st['title'], text)
    deck = gloss_line(deck, glossary, {}, html=False)
    lede = gloss_line(lede, glossary, {}, html=False)
    text, n_terms = gloss_body(text, glossary)
    write_glossary_page(site, glossary)

    if not title:
        d = datetime.date.fromisoformat(date)
        title = f"Disruption Report, {d:%A %b} {d.day}, {d.year}"
    fm = ['---',
          f'title: {yaml_str(title)}',
          f'date: {stamp}',
          f'posted: {posted}',
          f'kind: {kind}',
          f'headline: {yaml_str(typeset(headline))}',
          f'deck: {yaml_str(typeset(deck))}',
          f'lede: {yaml_str(typeset(lede))}',
          f'summary: {yaml_str(typeset(summary))}',
          f'window: {yaml_str(window)}',
          f'sources: {sources}',
          f'sections: {len(sections)}',
          f'terms: {n_terms}',
          'stories:' if stories else 'stories: []']
    if '--no-lead' in argv:
        fm.insert(4, 'lead: false')
    for s in stories:
        fm.append(f'  - title: {yaml_str(s["title"])}')
        fm.append('    places: []  # ISO alpha-3 codes or HORMUZ; used by the findings map')
        for k in ('section', 'cause', 'cause_class', 'deck'):
            fm.append(f'    {k}: {yaml_str(s[k])}')
        fm.append('    terms: [' + ', '.join(yaml_str(t) for t in s['terms']) + ']')
    fm += ['---', '']
    out = site / '_days' / f'{slug}.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(fm) + '\n{% raw %}\n' + text + '{% endraw %}\n', encoding='utf-8')
    print(f'{out}: {headline!r} | {len(stories)} stories, {sources} sources, {len(sections)} sections, {n_terms} terms explained')
    print('Next: fill each story\'s places, then run python3 -I scripts/finish_edition.py . ' + slug +
          ' to add the findings map and the PDF.')


if __name__ == '__main__':
    main()
