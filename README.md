# Disruption Reports

Daily executive reports on cyber incidents, infrastructure outages and disruption or degradation across every domain, one page per day. Built with Jekyll for GitHub Pages.

Each report keeps its full numbered source list. On the page, every bracketed citation like [4] links to its source at the bottom.

## Add a day

1. Export the day's report as Markdown.
2. Run `python3 -I scripts/add_report.py REPORT.md . YYYY-MM-DD` from the repository root. It writes `_days/YYYY-MM-DD.md` with the title, summary, window and source count in the front matter, and drops the byline line under the title. Add `--baseline` for a multi-day baseline report.
3. In the new file's front matter, fill each top story's `places` with the ISO 3166 alpha-3 codes of the countries it happened in (for example `["UKR"]`), `["HORMUZ"]` for the Strait of Hormuz, or `[]` when it has no single place.
4. Run `python3 -I scripts/finish_edition.py . YYYY-MM-DD`. It adds the "Findings at a glance" block (section heat list and world map) and renders `assets/pdf/disruption-report-YYYY-MM-DD.pdf` for the Download PDF button. It needs jekyll, pycountry and weasyprint.
5. Commit and push. GitHub Pages rebuilds the site in a minute or two.

How the findings shading works: it follows the report's own ranking of its top stories by consequence. Ranks 1 to 3 are "most serious", 4 to 6 "serious", 7 and lower "notable"; a section with no top story is "covered". The page says this next to the map. World shapes come from Natural Earth via the world-atlas package (scripts/geo).

The page appears at `/days/YYYY-MM-DD/`, and the home page lists it first. Nothing else needs editing.
