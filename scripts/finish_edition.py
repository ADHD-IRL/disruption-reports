#!/usr/bin/env python3
"""Finish editions after their front matter is written: findings map and PDF.

Usage: python3 -I scripts/finish_edition.py <repo> [name ...]
With no names, finishes the newest edition in _days.

For each edition:
  1. builds the site in a scratch folder,
  2. writes the "Findings at a glance" block (scripts/findings_map.py) when
     every top story has a `places` list,
  3. rebuilds, renders the day page to assets/pdf/disruption-report-<name>.pdf
     (scripts/make_pdf.py) and sets `pdf: true` in the front matter.
Needs: jekyll, pycountry, weasyprint.
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import findings_map  # noqa: E402
import make_pdf  # noqa: E402

SCRATCH = "/tmp/dr-finish-build"


def build(repo):
    if os.path.exists(SCRATCH):
        shutil.rmtree(SCRATCH)
    shutil.copytree(repo, SCRATCH, ignore=shutil.ignore_patterns(".git", "Gemfile", "Gemfile.lock", "_site"))
    subprocess.run(["jekyll", "build", "-q"], cwd=SCRATCH, check=True)
    return os.path.join(SCRATCH, "_site")


def set_flag(path, key):
    s = open(path, encoding="utf-8").read()
    cut = s.index("\n---", 4)
    if f"\n{key}:" in s[:cut]:
        return
    head = re.sub(r"\n(terms:[^\n]*)", rf"\n\1\n{key}: true", s[:cut], count=1)
    if f"\n{key}:" not in head:
        head = head + f"\n{key}: true"
    open(path, "w", encoding="utf-8").write(head + s[cut:])


def main(repo, names):
    repo = os.path.abspath(repo)
    if not names:
        names = [sorted(f[:-3] for f in os.listdir(os.path.join(repo, "_days")) if f.endswith(".md"))[-1]]
    site = build(repo)
    mapped = []
    for n in names:
        if findings_map.build(repo, n, os.path.join(site, "days", n, "index.html")):
            mapped.append(n)
    site = build(repo)
    out_dir = os.path.join(repo, "assets", "pdf")
    os.makedirs(out_dir, exist_ok=True)
    for n in names:
        make_pdf.main(site, n, os.path.join(out_dir, f"disruption-report-{n}.pdf"))
        set_flag(os.path.join(repo, "_days", n + ".md"), "pdf")
    print("map:", ", ".join(mapped) or "none")
    print("no map:", ", ".join(n for n in names if n not in mapped) or "none")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
