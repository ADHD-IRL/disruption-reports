#!/usr/bin/env python3
"""Build the "Findings at a glance" block for one edition.

Usage: python3 -I scripts/findings_map.py <repo> <slug> <built_day_html>

Reads the edition's front matter (top stories, with their rank by order,
section and places) and the section headings of the built day page, then
writes _includes/findings/<slug>.html and sets `findings_map: true` in
the edition's front matter.

Significance rule (shown to readers next to the map): it follows the
report's own ranking of its top stories by consequence. Ranks 1 to 3 are
"Most serious", 4 to 6 "Serious", 7 and below "Notable". A section with
no top story is "Covered". It is a reading aid, not an official rating.
"""
import html
import json
import math
import os
import re
import sys

import pycountry
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))

LEVELS = {3: "Most serious", 2: "Serious", 1: "Notable", 0: "Covered"}
FILL = {0: "#e4ded3", 1: "#efc76a", 2: "#e07b39", 3: "#b3261e"}  # light theme
SKIP_SECTIONS = re.compile(r"executive summary|coverage notes|key terms|sources", re.I)

# Places at sea get a marker but shade no country.
POINTS = {
    "HORMUZ": ("Strait of Hormuz", 56.4, 26.4),
    "REDSEA": ("Red Sea", 38.5, 20.0),
    "BLACKSEA": ("Black Sea", 34.0, 43.3),
}
# Countries too small for the 110m map: marker only.
SMALL = {
    "BHR": (50.55, 26.07), "MLT": (14.4, 35.9), "SGP": (103.8, 1.35),
    "HKG": (114.17, 22.3), "MDV": (73.5, 4.2), "MUS": (57.55, -20.2),
}
NAMES = {
    "USA": "United States", "GBR": "United Kingdom", "RUS": "Russia", "IRN": "Iran",
    "COD": "DR Congo", "COG": "Republic of the Congo", "PRK": "North Korea",
    "KOR": "South Korea", "SYR": "Syria", "VEN": "Venezuela", "BOL": "Bolivia",
    "TZA": "Tanzania", "MDA": "Moldova", "VNM": "Vietnam", "LAO": "Laos",
    "TWN": "Taiwan", "PSE": "Palestinian territories", "ARE": "United Arab Emirates",
    "CZE": "Czech Republic", "TUR": "Turkey", "SSD": "South Sudan",
}
# Close-ups drawn when three or more marked places fall inside.
CLOSEUPS = [
    ("Middle East close-up", (24.0, 68.0, 11.0, 40.0)),
    ("Europe close-up", (-12.0, 46.0, 34.0, 67.0)),
]

W = 960.0


# ---------- Equal Earth projection ----------
A1, A2, A3, A4 = 1.340264, -0.081106, 0.000893, 0.003796
M = math.sqrt(3) / 2


def ee(lon, lat):
    lam, phi = math.radians(lon), math.radians(lat)
    t = math.asin(M * math.sin(phi))
    t2, t6 = t * t, t ** 6
    x = lam * math.cos(t) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)))
    y = t * (A1 + A2 * t2 + t6 * (A3 + A4 * t2))
    return x, y


X0, _ = ee(-180, 0)
X1, _ = ee(180, 0)
_, YT = ee(0, 84)
_, YB = ee(0, -57)
SCALE = W / (X1 - X0)
H = (YT - YB) * SCALE


def proj(lon, lat):
    x, y = ee(lon, lat)
    return (x - X0) * SCALE, (YT - y) * SCALE


# ---------- TopoJSON ----------
def load_world():
    topo = json.load(open(os.path.join(HERE, "geo", "countries-110m.json")))
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append((x * sx + tx, y * sy + ty))
        arcs.append(pts)

    def ring(idx):
        pts = []
        for i in idx:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.extend(a if not pts else a[1:])
        # rings that cross the date line: fold the far side onto the edge
        lons = [p[0] for p in pts]
        if max(lons) - min(lons) > 270:
            east = sum(1 for x in lons if x > 0) >= len(lons) / 2
            pts = [((max(x, 179.9) if east and x < 0 else min(x, -179.9) if not east and x > 0 else x), y) for x, y in pts]
        return pts

    world = {}
    for g in topo["objects"]["countries"]["geometries"]:
        gid = g.get("id")
        if gid == "010":  # Antarctica
            continue
        if g["type"] == "Polygon":
            polys = [[ring(r) for r in g["arcs"]]]
        elif g["type"] == "MultiPolygon":
            polys = [[ring(r) for r in p] for p in g["arcs"]]
        else:
            continue
        world.setdefault(gid, {"name": g["properties"].get("name", ""), "polys": []})
        world[gid]["polys"].extend(polys)
    return world


def numeric(a3):
    c = pycountry.countries.get(alpha_3=a3)
    return c.numeric if c else None


def country_label(gid, fallback):
    c = pycountry.countries.get(numeric=gid)
    return place_name(c.alpha_3) if c else fallback


def place_name(a3):
    if a3 in POINTS:
        return POINTS[a3][0]
    if a3 in NAMES:
        return NAMES[a3]
    c = pycountry.countries.get(alpha_3=a3)
    if not c:
        return a3
    return getattr(c, "common_name", None) or c.name


def ring_area_centroid(pts):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        f = x0 * y1 - x1 * y0
        a += f
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    if abs(a) < 1e-9:
        return 0.0, pts[0]
    return a / 2, (cx / (3 * a), cy / (3 * a))


def path_d(polys, fx=proj, fine=False):
    out = []
    for poly in polys:
        for r in poly:
            pts = [fx(lon, lat) for lon, lat in r]
            # drop near-duplicate points to keep the file small
            keep = [pts[0]]
            for p in pts[1:]:
                if abs(p[0] - keep[-1][0]) + abs(p[1] - keep[-1][1]) > (0.3 if fine else 1.1):
                    keep.append(p)
            if len(keep) < 3:
                continue
            fmt = "{:.1f},{:.1f}" if fine else "{:.0f},{:.0f}"
            out.append("M" + "L".join(fmt.format(x, y) for x, y in keep) + "Z")
    return "".join(out)


def centroid(polys):
    best = None
    for poly in polys:
        pts = [proj(lon, lat) for lon, lat in poly[0]]
        a, c = ring_area_centroid(pts)
        if best is None or abs(a) > best[0]:
            best = (abs(a), c)
    return best[1]


# ---------- data ----------
def read_front(path):
    s = open(path, encoding="utf-8").read()
    i = s.index("\n---", 4)
    return yaml.safe_load(s[4:i]), s, i


def level_for_rank(r):
    return 3 if r <= 3 else 2 if r <= 6 else 1


def sections_from_html(built):
    h = open(built, encoding="utf-8").read()
    report = h.split('class="report"', 1)[-1]
    out = []
    for m in re.finditer(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', report, re.S):
        text = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        text = re.sub(r"^\d+\.\s*", "", text)
        if SKIP_SECTIONS.search(text):
            continue
        out.append((m.group(1), text))
    return out


def esc(s):
    return html.escape(str(s), quote=True)


# ---------- markers ----------
def place_markers(items, size):
    """items: list of dict(x, y, label). Nudge pills apart vertically."""
    h = size * 1.5
    for it in items:
        it["w"] = size * (0.62 * len(it["label"]) + 1.1)
        it["mx"], it["my"] = it["x"], it["y"]
    for _ in range(60):
        moved = False
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if abs(a["mx"] - b["mx"]) < (a["w"] + b["w"]) / 2 + 2 and abs(a["my"] - b["my"]) < h + 2:
                    push = (h + 2 - abs(a["my"] - b["my"])) / 2 + 0.5
                    if a["my"] <= b["my"]:
                        a["my"] -= push
                        b["my"] += push
                    else:
                        a["my"] += push
                        b["my"] -= push
                    moved = True
        if not moved:
            break
    return h


def marker_svg(items, size, h):
    out = []
    for it in items:
        if math.hypot(it["mx"] - it["x"], it["my"] - it["y"]) > h * 0.6:
            out.append(f'<line class="fm-lead" x1="{it["x"]:.1f}" y1="{it["y"]:.1f}" x2="{it["mx"]:.1f}" y2="{it["my"]:.1f}" stroke="#141414" stroke-width="{size*0.09:.2f}"/>')
            out.append(f'<circle class="fm-dot" cx="{it["x"]:.1f}" cy="{it["y"]:.1f}" r="{size*0.22:.2f}" fill="#141414"/>')
        x, y, w = it["mx"], it["my"], it["w"]
        out.append(
            f'<g class="fm-pin"><title>{esc(it["title"])}</title>'
            f'<rect x="{x-w/2:.1f}" y="{y-h/2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h/2:.1f}" fill="#141414" stroke="#fffdf9" stroke-width="{size*0.12:.2f}"/>'
            f'<text x="{x:.1f}" y="{y+size*0.36:.1f}" font-size="{size:.1f}" text-anchor="middle" fill="#fffdf9" font-family="Inter, Arial, sans-serif" font-weight="700">{esc(it["label"])}</text></g>'
        )
    return "".join(out)


def build(repo, slug, built):
    day = os.path.join(repo, "_days", slug + ".md")
    fm, src, cut = read_front(day)
    stories = fm.get("stories") or []
    if not stories or any("places" not in s for s in stories):
        print(f"{slug}: stories without places, no map")
        return False
    sections = sections_from_html(built)
    sec_names = [t for _, t in sections]
    for s in stories:
        if s.get("section") and s["section"] not in sec_names:
            print(f"{slug}: story section {s['section']!r} not a heading, no map")
            return False

    world = load_world()

    # best level and ranks per place
    per_place = {}
    for r, s in enumerate(stories, 1):
        for p in s.get("places") or []:
            d = per_place.setdefault(p, {"ranks": [], "level": 0})
            d["ranks"].append(r)
            d["level"] = max(d["level"], level_for_rank(r))
    country_level = {}
    for p, d in per_place.items():
        if p in POINTS or p in SMALL:
            continue
        n = numeric(p)
        if n and n in world:
            country_level[n] = d["level"]
        elif p not in POINTS:
            print(f"{slug}: no shape for {p}, marker only if known")

    # marker anchor points
    anchors = {}
    for p in per_place:
        if p in POINTS:
            anchors[p] = proj(POINTS[p][1], POINTS[p][2])
        elif p in SMALL:
            anchors[p] = proj(*SMALL[p])
        else:
            n = numeric(p)
            if n and n in world:
                anchors[p] = centroid(world[n]["polys"])

    # ---- world map svg ----
    paths = []
    for gid, c in world.items():
        lv = country_level.get(gid, 0)
        cls = f"fm-c fm-lv{lv}" if lv else "fm-c fm-land"
        title = f"<title>{esc(country_label(gid, c['name']))}: {LEVELS[lv]}</title>" if lv else ""
        paths.append(f'<path class="{cls}" fill="{FILL[lv]}" d="{path_d(c["polys"])}">{title}</path>')

    def items_for(bbox=None):
        out = []
        for p, (x, y) in anchors.items():
            if bbox:
                lon0, lon1, lat0, lat1 = bbox
                bx0, by1 = proj(lon0, lat0)
                bx1, by0 = proj(lon1, lat1)
                if not (bx0 <= x <= bx1 and by0 <= y <= by1):
                    continue
            ranks = per_place[p]["ranks"]
            out.append({
                "x": x, "y": y, "label": ",".join(map(str, ranks)),
                "title": f"{place_name(p)}: top stor{'y' if len(ranks)==1 else 'ies'} {', '.join('#'+str(r) for r in ranks)}",
            })
        return out

    size = 17.0
    wi = items_for()
    h = place_markers(wi, size)
    svg_world = (
        f'<svg class="fm-svg" viewBox="0 0 {W:.0f} {H:.0f}" role="img" aria-labelledby="fm-t-{slug}" '
        f'xmlns="http://www.w3.org/2000/svg"><title id="fm-t-{slug}">World map: countries shaded by the most serious top story there; numbers are story ranks</title>'
        f'<g class="fm-countries" stroke="#fffdf9" stroke-width="0.5">{"".join(paths)}</g>{marker_svg(wi, size, h)}</svg>'
    )

    # ---- close-ups ----
    closeups = []
    for name, bbox in CLOSEUPS:
        lon0, lon1, lat0, lat1 = bbox
        x0, y1 = proj(lon0, lat0)
        x1, y0 = proj(lon1, lat1)
        ci = items_for(bbox)
        if len(ci) < 3:
            continue
        vw, vh = x1 - x0, y1 - y0
        csize = size * vw / W * 1.9
        ch = place_markers(ci, csize)
        cpaths = []
        for gid, c in world.items():
            # keep countries with any point near the box
            near = any(
                lon0 - 4 <= lon <= lon1 + 4 and lat0 - 4 <= lat <= lat1 + 4
                for poly in c["polys"] for lon, lat in poly[0]
            )
            if not near:
                continue
            lv = country_level.get(gid, 0)
            cls = f"fm-c fm-lv{lv}" if lv else "fm-c fm-land"
            title = f"<title>{esc(country_label(gid, c['name']))}: {LEVELS[lv]}</title>" if lv else ""
            cpaths.append(f'<path class="{cls}" fill="{FILL[lv]}" d="{path_d(c["polys"], fine=True)}">{title}</path>')
        cid = f"fm-{slug}-{len(closeups)}"
        closeups.append(
            f'<figure class="fm-close"><figcaption>{esc(name)}</figcaption>'
            f'<svg class="fm-svg" viewBox="{x0:.1f} {y0:.1f} {vw:.1f} {vh:.1f}" role="img" aria-label="{esc(name)}" xmlns="http://www.w3.org/2000/svg">'
            f'<clipPath id="{cid}"><rect x="{x0:.1f}" y="{y0:.1f}" width="{vw:.1f}" height="{vh:.1f}"/></clipPath>'
            f'<g clip-path="url(#{cid})"><g class="fm-countries" stroke="#fffdf9" stroke-width="{0.5*vw/W*1.6:.2f}">{"".join(cpaths)}</g>'
            f'{marker_svg(ci, csize, ch)}</g></svg></figure>'
        )

    # ---- section heat list ----
    sec_rows = []
    for sid, name in sections:
        ranks = [r for r, s in enumerate(stories, 1) if s.get("section") == name]
        lv = level_for_rank(min(ranks)) if ranks else 0
        bars = "".join('<i class="on"></i>' if k < lv else "<i></i>" for k in range(3))
        tops = (
            ("Top stor" + ("y " if len(ranks) == 1 else "ies ") + ", ".join("#" + str(r) for r in ranks))
            if ranks else "No top story"
        )
        sec_rows.append(
            f'<li class="fs-row fm-lv{lv}"><a href="#{esc(sid)}"><span class="fs-name">{esc(name)}</span>'
            f'<span class="fs-meta"><span class="fs-bars" aria-hidden="true">{bars}</span>'
            f'<b class="fs-level">{LEVELS[lv]}</b><span class="fs-tops">{tops}</span></span></a></li>'
        )

    # ---- ranked list ----
    story_rows = []
    for r, s in enumerate(stories, 1):
        pl = s.get("places") or []
        where = ", ".join(place_name(p) for p in pl) if pl else "No single place"
        story_rows.append(
            f'<li><span class="fl-rank">{r}</span><span class="fl-body"><b>{esc(where)}</b> '
            f'<span class="fl-level fm-lv{level_for_rank(r)}">{LEVELS[level_for_rank(r)]}</span><br>'
            f'{esc(s.get("title",""))}</span></li>'
        )

    legend = "".join(
        f'<li><span class="sw fm-lv{lv}" aria-hidden="true"></span>{LEVELS[lv]}'
        f'{" (ranks 1 to 3)" if lv==3 else " (ranks 4 to 6)" if lv==2 else " (rank 7 or lower)" if lv==1 else ""}</li>'
        for lv in (3, 2, 1)
    )

    block = f"""<!-- Generated by scripts/findings_map.py for {slug}. Do not edit by hand. -->
<section class="findings" id="findings" aria-labelledby="findings-h">
  <h2 class="findings-h" id="findings-h">Findings at a glance</h2>
  <p class="fm-rule"><b>How the shading works:</b> it follows this report’s own ranking of its top stories by consequence. Ranks 1 to 3 are marked <i>most serious</i>, 4 to 6 <i>serious</i>, and 7 or lower <i>notable</i>. A section with no top story is marked <i>covered</i>. This is a reading aid, not an official threat rating.</p>
  <h3 class="fm-sub">What each section found</h3>
  <ol class="fs-list">{''.join(sec_rows)}</ol>
  <h3 class="fm-sub">Where the top stories happened</h3>
  <figure class="fm-map">{svg_world}</figure>
  {''.join(closeups)}
  <ul class="fm-legend">{legend}</ul>
  <p class="fm-note">Numbers on the map are story ranks. Places at sea, such as the Strait of Hormuz, get a number but no shading. Stories with no single place, such as global markets or software flaws, are listed below.</p>
  <ol class="fl-list">{''.join(story_rows)}</ol>
</section>
"""
    inc_dir = os.path.join(repo, "_includes", "findings")
    os.makedirs(inc_dir, exist_ok=True)
    open(os.path.join(inc_dir, slug + ".html"), "w", encoding="utf-8").write(block)

    if "\nfindings_map:" not in src[:cut]:
        head, rest = src[:cut], src[cut:]
        head = re.sub(r"\n(terms:[^\n]*)", r"\n\1\nfindings_map: true", head, count=1)
        open(day, "w", encoding="utf-8").write(head + rest)
    print(f"{slug}: map written ({len(per_place)} places, {len(sections)} sections, {len(closeups)} close-ups)")
    return True


if __name__ == "__main__":
    ok = build(sys.argv[1], sys.argv[2], sys.argv[3])
    sys.exit(0 if ok else 3)
