#!/usr/bin/env python3
"""
Checks on what the published page claims about itself.

    python3 test_build.py

Renders in memory and writes nothing, so it is safe to run on a dirty tree.
"""

import re
import sys
import xml.etree.ElementTree as ET

import build_board
import build_site

failures = []


def check(name: str, ok: bool, detail="") -> None:
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f"\n     {detail}" if not ok else ""))
    if not ok:
        failures.append(name)


tpl, rows, meta, sigs, trac, fund, treas = build_site.load()
page = build_site.render(tpl, rows, meta, sigs, trac, fund, treas)
mirror = build_site.to_markdown(page, rows, meta, sigs, fund)

# --- links
# The site is served from a project path, where "/data/x" leaves the site.
check("no root-absolute links", not re.findall(r'(?:href|src)="/[^"]*"', page))
ids = re.findall(r'\bid="([^"]+)"', page)
check("ids are unique", len(ids) == len(set(ids)))
missing = [a for a in re.findall(r'href="#([^"]+)"', page) if a not in ids]
check("in-page links resolve", not missing, missing)

deploy = (build_site.ROOT / ".github/workflows/deploy.yml").read_text()
wanted = {h for h in re.findall(r'href="([^"#:]+)"', page)}
absent = [w for w in wanted if w not in deploy]
check("every linked file is deployed", not absent, absent)
check("sitemap is deployed", "sitemap.xml" in deploy)
ET.fromstring(build_site.sitemap_xml())
check("canonical matches the serving address",
      f'<link rel="canonical" href="{build_site.SITE}/">' in page)
check("no domain means the Pages address",
      build_site.site_url("") == "https://pjdurden.github.io/agiasap")
check("a configured domain wins", build_site.site_url("example.org") == "https://example.org")

# --- dates: the build must not restamp when a source was read
check("retrieval dates are fixed in the template",
      len(re.findall(r"retrieved \d{4}-\d\d-\d\d", tpl)) == 3)
check("publication date is fixed", f'"datePublished": "{build_site.PUBLISHED}"' in page)

# --- board
for login in ("metamergebot", "pytorchbot", "dependabot[bot]", "Copilot", "some-ci"):
    check(f"{login} is automation", build_board.is_bot(login))
for login in ("jean-cinema", "robot-fan", "abbot", "x-agentic", "ggerganov"):
    check(f"{login} is a person", not build_board.is_bot(login))
sample = [{"login": "Alice"}, {"login": "bob"}, {"login": "metamergebot"}]
check("opt-out applies to data on disk",
      build_site.prune_board(sample, {"alice"}) == [{"login": "bob"}])

# --- treasury
fig = build_site.traction_figures(trac)
partial = {"usd_total": 5, "complete": False, "priced": True}
whole = {"usd_total": 5, "complete": True, "priced": True}
check("a partial read is labelled", "Received, at least" in build_site.traction_strip([], fig, partial))
check("a full read is not", "at least" not in build_site.traction_strip([], fig, whole))

# --- markdown mirror
check("line breaks keep their space", "intelligence, as soon as possible." in mirror)
check("mirror lists signatories", all(f"@{s['github']}" in mirror for s in sigs))
hostile = {"name": "Eve\n\n## Planted\n[x](https://evil.example)", "github": "eve", "lane": "infra",
           "signed": "2026-08-09", "affiliation": "a\n- planted"}
listed = build_site.to_markdown(page, rows, meta, [hostile], fund)
check("a signatory cannot add structure to the mirror",
      "\n## Planted" not in listed and "\n- planted" not in listed and "[x](" not in listed)
check("mirror lists wallets", all(w["address"] in mirror for w in fund.get("wallets") or []))


# --- contrast, WCAG AA for body text
def luminance(h: str) -> float:
    if len(h) == 4:
        h = "#" + "".join(c * 2 for c in h[1:])
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


blocks = re.findall(r"--paper: #.*?\}", tpl, re.S)
check("three palettes found", len(blocks) == 3)
for i, block in enumerate(blocks):
    c = dict(re.findall(r"--([\w-]+): (#[0-9a-f]+)", block))
    for fg, bg in (("ink-faint", "paper"), ("ink-faint", "wash"), ("ink-soft", "wash"),
                   ("mark", "wash"), ("on-mark", "mark")):
        ratio = contrast(c[fg], c[bg])
        check(f"palette {i}: {fg} on {bg} is at least 4.5", ratio >= 4.5, f"{ratio:.2f}")

if failures:
    sys.exit(f"\n{len(failures)} failed")
print("\nall checks passed")
