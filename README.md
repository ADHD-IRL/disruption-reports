# Disruption Reports

Daily executive reports on cyber incidents, infrastructure outages and disruption or degradation across every domain, one page per day. Built with Jekyll for GitHub Pages.

Each report keeps its full numbered source list. On the page, every bracketed citation like [4] links to its source at the bottom.

## Add a day

1. Export the day's report as Markdown.
2. Run `python3 -I scripts/add_report.py REPORT.md . YYYY-MM-DD` from the repository root. It writes `_days/YYYY-MM-DD.md` with the title, summary, window and source count in the front matter, and drops the byline line under the title. Add `--baseline` for a multi-day baseline report.
3. Commit and push. GitHub Pages rebuilds the site in a minute or two.

The page appears at `/days/YYYY-MM-DD/`, and the home page lists it first. Nothing else needs editing.
