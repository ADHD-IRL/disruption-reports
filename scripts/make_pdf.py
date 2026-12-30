#!/usr/bin/env python3
"""Render one built day page to a PDF with WeasyPrint.

Usage: python3 -I scripts/make_pdf.py <built_site_dir> <name> <out.pdf>

Uses the site's print stylesheet. Fetches nothing from the network: site
files come from the built folder and web fonts fall back to local ones.
Citations [n] become links to the numbered source list, as on the site.
"""
import os
import re
import sys

from weasyprint import HTML
from weasyprint.urls import URLFetcher, URLFetcherResponse

BASE = "/disruption-reports/"


def main(site, name, out):
    page = os.path.join(site, "days", name, "index.html")
    html = open(page, encoding="utf-8").read()

    # Number the sources and link the citations, as site.js does in browsers
    m = re.search(r'(<h2 id="sources"[^>]*>.*?</h2>\s*<ol)([^>]*)>(.*?)</ol>', html, re.S)
    if m:
        start = int((re.search(r'start="(\d+)"', m.group(2)) or [None, "1"])[1])
        items = re.split(r"(?=<li>)", m.group(3))
        n = start
        new = []
        for it in items:
            if it.startswith("<li>"):
                it = it.replace("<li>", f'<li id="src-{n}">', 1)
                n += 1
            new.append(it)
        top = n - 1
        html = html[: m.start()] + m.group(1) + m.group(2) + ' class="sources">' + "".join(new) + "</ol>" + html[m.end():]
        head, sources_part = html[: m.start()], html[m.start():]

        def link(mm):
            k = int(mm.group(1))
            return f'<a class="cite" href="#src-{k}">[{k}]</a>' if start <= k <= top else mm.group(0)

        # only in text, not inside tags
        head = re.sub(r"(>[^<]*)", lambda t: re.sub(r"\[(\d+)\]", link, t.group(1)), head)
        html = head + sources_part

    # PDF footer with the page's own address
    url = f"https://adhd-irl.github.io{BASE}days/{name}/"
    extra = (
        "<style>@page { size: Letter; margin: 16mm 15mm 18mm;"
        f" @bottom-left {{ content: 'The Disruption Report · {url}'; font: 8pt Inter, sans-serif; color: #555; }}"
        " @bottom-right { content: 'Page ' counter(page) ' of ' counter(pages); font: 8pt Inter, sans-serif; color: #555; } }"
        " body { font-family: 'DejaVu Serif', Georgia, serif; } .masthead .topline { display:flex }"
        " .report a[href^='http'] { color: #1d4f86; }</style>"
    )
    html = html.replace("</head>", extra + "</head>", 1)

    class Fetch(URLFetcher):
        def fetch(self, u, headers=None):
            def resp(body, mime):
                return URLFetcherResponse(u, body=body, headers={"Content-Type": mime})
            path = None
            if u.startswith("https://adhd-irl.github.io" + BASE):
                path = u[len("https://adhd-irl.github.io" + BASE):]
            elif u.startswith("file://") and BASE in u:
                path = u.split(BASE, 1)[1]
            if path is not None:
                f = os.path.join(site, path.split("?")[0].split("#")[0])
                if os.path.isdir(f):
                    f = os.path.join(f, "index.html")
                mime = "text/css" if f.endswith(".css") else "application/octet-stream"
                return resp(open(f, "rb").read(), mime)
            if u.startswith("data:"):
                return super().fetch(u, headers)
            # no network: fonts and anything else outside the site are skipped
            return resp(b"", "text/css")

    HTML(string=html, base_url=url, url_fetcher=Fetch()).write_pdf(out)
    print(out, os.path.getsize(out))


if __name__ == "__main__":
    main(*sys.argv[1:4])
