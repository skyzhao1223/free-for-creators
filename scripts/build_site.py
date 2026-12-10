#!/usr/bin/env python3
"""Build everything the website needs from data/*.json.

Outputs — ALL generated at deploy time and gitignored, like site/data/:

    site/data/*.json   per-category copies + manifest.json + all.json (one merged file)
    site/all.html      a fully static, crawlable mirror of every entry — no JavaScript
    site/all.zh-CN.html  the same mirror rendered from the *_zh fields in data/*.json
    site/sitemap.xml   all page URLs, with <lastmod> from the last commit that touched data/
    site/social-preview.png   byte-copy of assets/social-preview.png — og:image must be
                       served from the Pages domain; some crawlers (Twitter/X) fetch
                       raw.githubusercontent.com unreliably

Why all.html exists: site/index.html renders client-side, so a crawler that does not
execute JavaScript sees an empty directory — the site's whole value was invisible to
search. all.html gives crawlers the real content plus ItemList/Dataset JSON-LD.

Why these are NOT committed (they were, briefly): sitemap's <lastmod> and the JSON-LD
`dateModified` come from the last commit that touched data/. The commit that
regenerates them *is* a commit that touches data/, so a committed copy can never agree
with what CI computes — every data change failed its own sync check. A derived file
whose inputs include its own commit belongs in the build, not in git.

This file is the single implementation of the site build. It replaces the inline python
that used to be duplicated in .github/workflows/pages.yml and in CONTRIBUTING.md's
local-preview one-liner — three copies that could (and did) drift.

Usage:
    python3 scripts/build_site.py            # build everything into site/
    python3 scripts/build_site.py --out DIR  # put the payload somewhere else
    python3 scripts/build_site.py --check    # local: is my site/ preview stale?

Also fails when site/index.html's CAT_COLORS does not cover every CATEGORY_ORDER slug —
that map is the one site-side constant you must update by hand for a new category, and
this is the check CI does run.

Stdlib only (Python >= 3.9). License: CC0.
"""
import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SITE_DIR = ROOT / "site"
DEFAULT_OUT = SITE_DIR / "data"

sys.path.insert(0, str(ROOT / "scripts"))
from build_readme import (  # noqa: E402
    ATTR_DISPLAY, CATEGORY_ORDER, MON_DISPLAY, PAGES_URL, REPO, SIGNUP_DISPLAY, load_categories,
)
# Field notes are a second store (see scripts/experiences.py) with the same review flow:
# load_notes() re-validates every note against the directory that is being rendered.
from experiences import DISCUSSIONS, ISSUE_FORM, load_notes  # noqa: E402
# The entry-level diff of data/ between two refs is shared with the PR contract check on
# purpose: "what changed" must mean the same thing to the changelog and to the gate that
# allows one entry per pull request, or the changelog would announce edits the gate never saw.
from check_pr import describe_changes  # noqa: E402

ALL_HTML = SITE_DIR / "all.html"
ALL_HTML_ZH = SITE_DIR / "all.zh-CN.html"
SITEMAP = SITE_DIR / "sitemap.xml"
CHANGELOG = SITE_DIR / "changelog.html"
FEED = SITE_DIR / "feed.xml"
#: How much history the feed and the changelog cover. The feed is capped by readers, the
#: page is not — a reader subscribing to a directory wants the recent changes, a person
#: reading the page wants the whole story.
FEED_ENTRIES = 50
HISTORY_COMMITS = 400
SOCIAL_PNG_SRC = ROOT / "assets" / "social-preview.png"
SOCIAL_PNG = SITE_DIR / "social-preview.png"

# Labels for the static page. Kept here (not in build_readme.T) because they are
# page furniture, not README prose.
LABELS = {
    "title": "All resources — Free for Creators",
    "h1": "Every resource, in one static table",
    "intro": ("The interactive directory needs JavaScript. This page does not: it is the same "
              "%d entries, generated from the same data/*.json by the same build."),
    "interactive": "Open the interactive directory (search + filters)",
    "repo": "data/*.json on GitHub",
    "zh_readme": "简体中文 README",
    "th": ["Resource", "About", "License", "Attribution", "Monetization", "Sign-up"],
    "toc": "Categories",
    "license_note": ("Licenses change and this list is maintained by volunteers. It is not legal "
                     "advice — verify the current license on the source website before publishing, "
                     "especially for monetized or client work."),
    "generated": "Generated from data/*.json — do not edit by hand.",
    "notes_h2": "Creator field notes",
    "notes_lede": ("Write-ups from creators who used these sites: what they made, whether the licence "
                   "held up in practice, what they wish they had known. Every note links to the public "
                   "thread behind it."),
    "notes_empty": ("No field notes yet — yours could be the first. A note is a few sentences about one "
                    "resource: what you made, what the licence looked like in practice, what you would "
                    "tell the next creator."),
    "notes_source": "source thread",
    "notes_share": "Share your experience",
    "notes_discuss": "talk it through in Discussions",
    "alt_label": "简体中文版（无 JS）",
    "alt_href": "all.zh-CN.html",
    "last_change": "last data change: ",
    "meta_desc": ("All %d free resources for creators in one static, crawlable table: recorded "
                  "licence claims, provenance, attribution, monetization and sign-up per entry."),
    "og_alt": ("Free for Creators — free assets with recorded licence claims for video creators, "
               "streamers, podcasters, game devs and designers"),
    "skip": "Skip to the table",
}

# The static mirror was English-only for a long time even though every category and
# entry already carries Chinese fields. Same furniture, rendered from the same data.
LABELS_ZH = {
    "title": "全部资源 — Free for Creators",
    "h1": "所有资源，一张静态表",
    "intro": ("交互式目录需要 JavaScript；本页不需要：同样由同一份 data/*.json 生成的 "
              "%d 条资源。"),
    "interactive": "打开交互式目录（搜索 + 筛选）",
    "repo": "GitHub 上的 data/*.json",
    "zh_readme": "简体中文 README",
    "th": ["资源", "简介", "许可", "署名", "商用", "注册"],
    "toc": "分类",
    "license_note": ("许可会变，本清单由志愿者维护，不构成法律建议——发布前请到源站核对现行许可，"
                     "尤其是商用或客户项目。"),
    "generated": "由 data/*.json 生成——请勿手工编辑。",
    "notes_h2": "创作者使用经历",
    "notes_lede": ("来自真正用过这些站的人：做了什么、许可在实操里靠不靠得住、有什么希望早点知道。"
                   "每条都附上它来自的公开讨论。"),
    "notes_empty": ("还没有人分享——第一条可以是你。一条经历只要几句话：用了哪个站、做了什么、"
                    "许可在实操里什么情况、你会提醒下一个创作者什么。"),
    "notes_source": "原始讨论",
    "notes_share": "分享你的使用经历",
    "notes_discuss": "去 Discussions 聊聊",
    "alt_label": "English version (no JS)",
    "alt_href": "all.html",
    "last_change": "数据最后变更：",
    "meta_desc": "由同一份数据生成的 %d 条免费资源静态表，逐条列出许可、署名、商用与注册要求。",
    "og_alt": "Free for Creators — 经过许可核验的创作者免费素材清单",
    "skip": "跳到表格",
}

CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body {
  margin: 0; padding: 32px 20px 64px; max-width: 1080px; margin-inline: auto;
  font: 15px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", "PingFang SC",
        Helvetica, Arial, sans-serif, "Apple Color Emoji";
  color: #1b1d26; background: #fbfbfd;
}
h1 { font-size: 26px; letter-spacing: -.02em; margin: 0 0 6px; }
h2 { font-size: 19px; margin: 34px 0 4px; letter-spacing: -.01em; }
p.lede { margin: 0 0 18px; color: #555a6b; }
p.meta { margin: 6px 0 0; color: #6b7080; font-size: 12.5px; }
ul.changes { margin: 6px 0 0; padding-left: 20px; }
nav.toc { margin: 18px 0 8px; display: flex; flex-wrap: wrap; gap: 8px; }
nav.toc a { text-decoration: none; font-size: 13px; padding: 4px 10px; border-radius: 999px;
  border: 1px solid #dfe1ea; background: #fff; color: #2b2f3d; }
nav.toc a:hover { border-color: #6d28d9; color: #6d28d9; }
p.cat { margin: 0 0 10px; color: #555a6b; font-size: 14px; }
table { width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e4e6ef;
  border-radius: 10px; overflow: hidden; font-size: 13.5px; }
/* A table's auto layout will not shrink below its min-content width (520-630px with the
   secondary columns hidden), so on a phone it used to push the whole page sideways —
   up to 329px of document scroll at 320px wide. Scrolling the table inside its own box
   keeps the page width honest and leaves the <table> semantics the page exists for. */
.tbl-scroll { overflow-x: auto; -webkit-overflow-scrolling: touch; }
caption { caption-side: bottom; text-align: left; color: #6b7080; font-size: 12px; padding: 8px 2px; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #eef0f5; vertical-align: top; }
th { background: #f4f5fa; font-size: 11.5px; text-transform: uppercase; letter-spacing: .04em;
  color: #55596a; white-space: nowrap; }
tr:last-child td { border-bottom: 0; }
td.about { color: #3d4152; }
td.about em { color: #6b7080; }
.provenance { display: block; font-size: 12px; margin-top: 4px; overflow-wrap: anywhere; }
a { color: #5b21b6; }
a:hover { text-decoration: none; }
footer { margin-top: 40px; padding-top: 16px; border-top: 1px solid #e4e6ef;
  color: #6b7080; font-size: 12.5px; }
.skip { position: absolute; left: -9999px; }
.skip:focus { left: 8px; top: 8px; background: #5b21b6; color: #fff; padding: 8px 12px;
  border-radius: 6px; z-index: 9; }
/* The only prose section on this page: notes are read, not scanned, so they get cards
   instead of a table. minmax(260px) still fits a 320px phone inside the 20px page padding. */
.notes { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px;
  margin: 12px 0 6px; }
.note { border: 1px solid #e4e6ef; background: #fff; border-radius: 10px; padding: 12px 14px;
  overflow-wrap: anywhere; }
.note .entry { margin: 0 0 4px; font-size: 12.5px; }
.note h3 { font-size: 15px; margin: 2px 0 6px; letter-spacing: -.01em; }
.note p { margin: 0 0 8px; font-size: 13.5px; color: #3d4152; }
.note p.meta { margin: 0 0 4px; font-size: 12px; color: #6b7080; }
.notes-cta { margin: 10px 0 0; font-size: 13.5px; }
@media (prefers-color-scheme: dark) {
  body { color: #e8eaf6; background: #0a0a12; }
  p.lede, p.cat, td.about { color: #a7adca; }
  p.meta { color: #8b93b5; }
  td.about em { color: #8b93b5; }
  table { background: #12121c; border-color: #262636; }
  th { background: #191926; color: #a7adca; border-color: #262636; }
  th, td { border-bottom-color: #1f1f2c; }
  nav.toc a { background: #12121c; border-color: #262636; color: #cfd3ea; }
  a { color: #c4b5fd; }
  footer { border-color: #262636; color: #8b93b5; }
  .note { background: #12121c; border-color: #262636; }
  .note p { color: #a7adca; }
  .note p.meta { color: #8b93b5; }
}
/* Six columns want ~900px. A 768px iPad in portrait is below that, so drop License
   and Sign-up there (the four that remain still fit) rather than scrolling them off. */
@media (max-width: 900px) {
  .hide-sm { display: none; }
}
@media (max-width: 720px) {
  th, td { padding: 6px 7px; }
}
""".strip()


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def png_size(path):
    """(width, height) straight from the IHDR chunk — og:image dimensions stay derived."""
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit("%s is not a PNG" % path)
    return struct.unpack(">II", head[16:24])


def git(*args):
    return subprocess.run(["git"] + list(args), cwd=str(ROOT), capture_output=True, text=True, timeout=20)


def data_lastmod():
    """Date of the last commit that touched data/.

    A shallow clone grafts HEAD into a root commit, so `git log -- data/` reports HEAD
    even when HEAD never touched data/. Both CI workflows check out with
    `fetch-depth: 0`; anywhere else we warn and fall back to today rather than fail,
    because this value only ever reaches a deploy-time artifact.
    """
    try:
        if git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
            print("WARNING: shallow clone — sitemap <lastmod> falls back to today's date. "
                  "Run `git fetch --unshallow` for the real one.", file=sys.stderr)
            return date.today().isoformat()
        out = git("log", "-1", "--format=%cs", "--", "data/")
        stamp = out.stdout.strip()
        if out.returncode == 0 and re.match(r"^\d{4}-\d{2}-\d{2}$", stamp):
            return stamp
    except Exception:
        pass
    return date.today().isoformat()


def payloads(categories, notes=()):
    """{filename: content} for the deploy payload. Byte-identical to what pages.yml's
    inline python used to produce, so the deployed artifact does not change shape."""
    by_slug = {c["slug"]: c for c in categories}
    out = {}
    for slug in CATEGORY_ORDER:
        out["%s.json" % slug] = (DATA_DIR / ("%s.json" % slug)).read_text(encoding="utf-8")
    out["manifest.json"] = json.dumps([{"slug": s} for s in CATEGORY_ORDER])
    out["all.json"] = json.dumps(
        {"total": sum(len(by_slug[s]["entries"]) for s in CATEGORY_ORDER),
         "categories": [by_slug[s] for s in CATEGORY_ORDER]},
        ensure_ascii=False,
    )
    # The client resolves each note's entry from all.json by url, so the store ships as
    # written — one shape, validated once, by scripts/experiences.py.
    out["experiences.json"] = json.dumps({"version": 1, "notes": list(notes)}, ensure_ascii=False)
    return out


def jsonld(categories, total, lastmod):
    """ItemList + Dataset structured data with the real counts."""
    items = []
    pos = 0
    for c in categories:
        for e in c["entries"]:
            pos += 1
            items.append({"@type": "ListItem", "position": pos, "name": e["name"], "url": e["url"]})
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "ItemList",
                "name": "Free for Creators — all resources",
                "description": "Directory of free assets with recorded licence claims and provenance "
                               "for video creators, streamers, podcasters, game developers, musicians and designers.",
                "numberOfItems": total,
                "itemListElement": items,
            },
            {
                "@type": "Dataset",
                "name": "Free for Creators",
                "description": "Structured, CC0-licensed directory of free creative assets with "
                               "license, attribution, monetization and sign-up facts per entry.",
                "url": PAGES_URL + "all.html",
                "license": "https://creativecommons.org/publicdomain/zero/1.0/",
                "dateModified": lastmod,
                "distribution": {
                    "@type": "DataDownload",
                    "encodingFormat": "application/json",
                    "contentUrl": PAGES_URL + "data/all.json",
                },
                "creator": {"@type": "Organization", "name": "github.com/" + REPO},
            },
        ],
    }


def render_notes_section(categories, notes, lang="en"):
    """The field-notes block for all.html — prose, so it sits outside the tables.

    Rendered even when the store is empty: the empty state is the invitation, and a
    crawler that reaches this page should find the same call to contribute that a
    reader does.
    """
    labels = LABELS_ZH if lang == "zh" else LABELS
    index = {}
    for c in categories:
        for e in c["entries"]:
            index.setdefault(e["url"], e)
    out = []
    a = out.append
    a('<section aria-labelledby="h-notes">')
    a('<h2 id="h-notes">%s%s</h2>' % (esc(labels["notes_h2"]),
                                      " <span aria-hidden=\"true\">·</span> %d" % len(notes) if notes else ""))
    a('<p class="cat">%s</p>' % esc(labels["notes_lede"] if notes else labels["notes_empty"]))
    if notes:
        a('<div class="notes">')
        for note in sorted(notes, key=lambda n: (n["date"], n["id"]), reverse=True):
            entry = index.get(note.get("entry_url"))
            a('<article class="note" id="note-%s">' % esc(note["id"]))
            if entry:
                a('<p class="entry"><a href="%s" rel="noopener">%s</a></p>'
                  % (esc(entry["url"]), esc(entry["name"])))
            a("<h3>%s</h3>" % esc(note["title"]))
            a("<p>%s</p>" % esc(note["body"]))
            if note.get("tags"):
                a('<p class="meta">%s</p>' % esc(" · ".join("#" + t for t in note["tags"])))
            a('<p class="meta">@<a href="https://github.com/%s" rel="noopener">%s</a> · %s · '
              '<a href="%s" rel="noopener">%s</a></p>'
              % (esc(note["author"]), esc(note["author"]), esc(note["date"]),
                 esc(note["evidence"]), esc(labels["notes_source"])))
            a("</article>")
        a("</div>")
    a('<p class="notes-cta"><a href="%s">%s</a> · <a href="%s">%s</a></p>'
      % (esc(ISSUE_FORM), esc(labels["notes_share"]), esc(DISCUSSIONS), esc(labels["notes_discuss"])))
    a("</section>")
    return out


def licence_provenance(entry):
    """An explicit dated source record, or an honest absence — never a blanket verdict."""
    checked, source = entry.get("license_checked"), entry.get("license_source")
    if not checked or not source:
        return '<span class="provenance">No licence verification record</span>'
    return ('<span class="provenance">Licence check recorded: <time datetime="%s">%s</time>'
            ' · <a href="%s" rel="noopener">Source</a></span>'
            % (esc(checked), esc(checked), esc(source)))


def render_all_html(categories, total, lastmod, notes=(), lang="en"):
    labels = LABELS_ZH if lang == "zh" else LABELS
    attr, mon, sig = ATTR_DISPLAY[lang], MON_DISPLAY[lang], SIGNUP_DISPLAY[lang]
    page_name = "all.zh-CN.html" if lang == "zh" else "all.html"
    canonical = PAGES_URL + page_name
    out = []
    a = out.append
    a("<!doctype html>")
    a('<html lang="%s">' % ("zh-CN" if lang == "zh" else "en"))
    a("<head>")
    a('<meta charset="utf-8">')
    a('<meta name="viewport" content="width=device-width, initial-scale=1">')
    a("<title>%s</title>" % esc(labels["title"]))
    a('<meta name="description" content="%s">' % esc(labels["meta_desc"] % total))
    a('<link rel="canonical" href="%s">' % esc(canonical))
    a('<link rel="alternate" hreflang="en" href="%sall.html">' % PAGES_URL)
    a('<link rel="alternate" hreflang="zh-CN" href="%sall.zh-CN.html">' % PAGES_URL)
    a('<meta name="robots" content="index,follow">')
    a('<meta property="og:title" content="%s">' % esc(labels["title"]))
    a('<meta property="og:type" content="website">')
    a('<meta property="og:url" content="%s">' % esc(canonical))
    img_w, img_h = png_size(SOCIAL_PNG_SRC)
    a('<meta property="og:image" content="%ssocial-preview.png">' % PAGES_URL)
    a('<meta property="og:image:width" content="%d">' % img_w)
    a('<meta property="og:image:height" content="%d">' % img_h)
    a('<meta property="og:image:alt" content="%s">' % esc(labels["og_alt"]))
    # `<` is escaped as \u003c so a name/url containing "</script>" cannot terminate the
    # block early. Inside <script> HTML entities are NOT decoded, so & stays literal.
    ld = json.dumps(jsonld(categories, total, lastmod), ensure_ascii=False,
                    separators=(",", ":")).replace("<", "\\u003c")
    a('<script type="application/ld+json">%s</script>' % ld)
    a("<style>%s</style>" % CSS)
    a("</head>")
    a("<body>")
    a('<a class="skip" href="#main">%s</a>' % esc(labels["skip"]))
    a('<main id="main" tabindex="-1">')
    a("<h1>%s</h1>" % esc(labels["h1"]))
    a('<p class="lede">%s</p>' % esc(labels["intro"] % total))
    links = [(PAGES_URL, labels["interactive"]),
             ("https://github.com/%s/tree/main/data" % REPO, labels["repo"]),
             (labels["alt_href"], labels["alt_label"]),
             ("https://github.com/%s/blob/main/README.zh-CN.md" % REPO, labels["zh_readme"])]
    a('<p class="lede">%s</p>' % " · ".join(
        '<a href="%s">%s</a>' % (esc(href), esc(text)) for href, text in links))
    a('<nav class="toc" aria-label="%s">' % esc(labels["toc"]))
    for c in categories:
        name = (c.get("category_zh") or c["category"]) if lang == "zh" else c["category"]
        a('<a href="#%s">%s (%d)</a>' % (esc(c["slug"]), esc(name), len(c["entries"])))
    a('<a href="#notes">%s</a>' % esc(labels["notes_h2"]))
    a("</nav>")
    for c in categories:
        name = (c.get("category_zh") or c["category"]) if lang == "zh" else c["category"]
        desc = (c.get("description_zh") or c["description"]) if lang == "zh" else c["description"]
        a('<section aria-labelledby="h-%s">' % esc(c["slug"]))
        a('<h2 id="h-%s">%s <span aria-hidden="true">·</span> %d</h2>'
          % (esc(c["slug"]), esc(name), len(c["entries"])))
        a('<p class="cat">%s</p>' % esc(desc))
        a('<div class="tbl-scroll">')
        a("<table>")
        a("<caption>%s</caption>" % esc(name))
        a("<thead><tr>" + "".join(
            '<th scope="col"%s>%s</th>' % (' class="hide-sm"' if i in (2, 5) else "", esc(h))
            for i, h in enumerate(labels["th"])) + "</tr></thead>")
        a("<tbody>")
        for e in c["entries"]:
            desc = (e.get("description_zh") or e["description"]) if lang == "zh" else e["description"]
            about = esc(desc)
            note = (e.get("notes_zh") or e.get("notes")) if lang == "zh" else e.get("notes")
            if note:
                about += " <em>%s</em>" % esc(note)
            about += licence_provenance(e)
            a("<tr>")
            a('<th scope="row"><a href="%s" rel="noopener">%s</a></th>' % (esc(e["url"]), esc(e["name"])))
            a('<td class="about">%s</td>' % about)
            a('<td class="hide-sm">%s</td>' % esc(e["license"]))
            a("<td>%s</td>" % esc(attr.get(e["attribution"], e["attribution"])))
            a("<td>%s</td>" % esc(mon.get(e["monetization"], e["monetization"])))
            a('<td class="hide-sm">%s</td>' % esc(sig.get(e.get("signup", "unknown"), "?")))
            a("</tr>")
        a("</tbody></table>")
        a("</div>")
        a("</section>")
    out.extend(render_notes_section(categories, notes, lang))
    a("</main>")
    a("<footer>")
    a("<p>%s</p>" % esc(labels["license_note"]))
    a("<p>%s · <a href=\"https://creativecommons.org/publicdomain/zero/1.0/\">CC0</a> · %s</p>"
      % (esc(labels["generated"]), esc(labels["last_change"] + lastmod)))
    a("</footer>")
    a("</body>")
    a("</html>")
    return "\n".join(out) + "\n"


def render_sitemap(lastmod):
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n"
            "  <url>\n    <loc>%s</loc>\n    <lastmod>%s</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n    <priority>1.0</priority>\n  </url>\n"
            "  <url>\n    <loc>%sall.html</loc>\n    <lastmod>%s</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n    <priority>0.9</priority>\n  </url>\n"
            "  <url>\n    <loc>%sall.zh-CN.html</loc>\n    <lastmod>%s</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n    <priority>0.9</priority>\n  </url>\n"
            "  <url>\n    <loc>%schangelog.html</loc>\n    <lastmod>%s</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n    <priority>0.6</priority>\n  </url>\n"
            "  <url>\n    <loc>%sfeed.xml</loc>\n    <lastmod>%s</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n    <priority>0.3</priority>\n  </url>\n"
            "</urlset>\n" % (PAGES_URL, lastmod, PAGES_URL, lastmod, PAGES_URL, lastmod,
                             PAGES_URL, lastmod, PAGES_URL, lastmod))


KIND_VERB = {"added": "Added", "corrected": "Corrected", "removed": "Removed"}


def change_sentence(change):
    """One line a reader can act on: what happened to which resource, and where."""
    kind = change["kind"]
    entry = change.get("entry") or {}
    where = change.get("category") or change["file"].replace(".json", "")
    if kind in ("category-added", "category-removed"):
        return "%s the %s category" % ("Added" if kind == "category-added" else "Removed", where)
    return "%s %s to %s" % (KIND_VERB.get(kind, kind.title()), entry.get("name", "?"), where)


def feed_entry_title(changes):
    if len(changes) == 1:
        return change_sentence(changes[0])
    seen = []
    for change in changes:
        if change.get("category") not in seen:
            seen.append(change.get("category"))
    tail = ", ".join(seen[:3]) + (" and more" if len(seen) > 3 else "")
    return "%d entry changes in %s" % (len(changes), tail)


def git_objects(specs):
    """Read objects in one process: {spec: (kind, payload, oid_bytes) or None}.

    cat-file frames blobs by byte length, not lines: JSON and binary tree entries may
    contain newlines. Missing parent/directory objects are normal for early history.
    """
    specs = list(dict.fromkeys(specs))
    if not specs:
        return {}
    proc = subprocess.run(
        ["git", "cat-file", "--batch"], cwd=str(ROOT),
        input=("\n".join(specs) + "\n").encode("ascii"),
        capture_output=True, timeout=20, check=True,
    )
    data, cursor, objects = proc.stdout, 0, {}
    for spec in specs:
        end = data.index(b"\n", cursor)
        header = data[cursor:end].split()
        cursor = end + 1
        if header[-1] == b"missing":
            objects[spec] = None
            continue
        oid, kind, raw_size = header
        size = int(raw_size)
        payload = data[cursor:cursor + size]
        if len(payload) != size or data[cursor + size:cursor + size + 1] != b"\n":
            raise ValueError("Truncated git object: " + spec)
        objects[spec] = (kind.decode("ascii"), payload, len(oid) // 2)
        cursor += size + 1
    return objects


def category_trees(refs):
    """Read data/ snapshots with two batched Git calls and one decode per blob.

    A raw tree is 'mode name\\0<binary oid>' repeated; directories (such as field
    notes) stay outside the category store, exactly as in check_pr.categories_at().
    Hash length comes from each batch header, so SHA-256 repositories work too.
    """
    refs = list(dict.fromkeys(refs))
    trees = git_objects(ref + ":data" for ref in refs)
    files_by_ref = {}
    for ref in refs:
        tree = trees[ref + ":data"]
        if tree is None or tree[0] != "tree":
            files_by_ref[ref] = {}
            continue
        _, raw, oid_bytes = tree
        cursor, files = 0, {}
        while cursor < len(raw):
            end = raw.index(b"\0", cursor)
            mode, name = raw[cursor:end].split(b" ", 1)
            oid = raw[end + 1:end + 1 + oid_bytes]
            if len(oid) != oid_bytes:
                raise ValueError("Truncated git tree: " + ref)
            cursor = end + 1 + oid_bytes
            if mode != b"40000" and name.endswith(b".json"):
                files["data/" + name.decode("utf-8")] = oid.hex()
        files_by_ref[ref] = files
    blobs = git_objects(oid for files in files_by_ref.values() for oid in files.values())
    decoded = {}
    for oid, blob in blobs.items():
        if blob is not None and blob[0] == "blob":
            try:
                decoded[oid] = json.loads(blob[1])
            except (ValueError, UnicodeError):
                continue  # malformed historical JSON is not a category snapshot
    return {ref: {name: decoded[oid] for name, oid in files.items() if oid in decoded}
            for ref, files in files_by_ref.items()}


def data_history(limit=HISTORY_COMMITS):
    """Newest-first [{sha, date, subject, changes}] for commits that touched data/.

    Derived from git history rather than from a hand-kept file, so it cannot be forgotten.
    That is also why it is a deploy-time artifact and not a committed CHANGELOG.md: the
    commit that regenerates such a file would change the history it is derived from, and a
    pull request adding an entry would fail a sync check it cannot satisfy without knowing
    how GitHub will merge it.
    """
    try:
        log = git("log", "--format=%H%x1f%cs%x1f%s%x1f%P", "-n", str(limit), "--", "data/")
    except Exception:
        return []
    if log.returncode != 0:
        return []
    commits, parents = [], {}
    for line in log.stdout.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 4:
            continue
        commits.append({"sha": parts[0], "date": parts[1], "subject": parts[2], "changes": []})
        parents[parts[0]] = parts[3].split()[0] if parts[3] else None
    try:
        snapshots = category_trees([ref for c in commits
                                    for ref in (c["sha"], parents[c["sha"]]) if ref])
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    for commit in commits:
        parent = parents[commit["sha"]]
        if parent is None:
            continue  # the root commit has no parent to diff against
        head_docs = snapshots[commit["sha"]]
        base_docs = snapshots[parent]
        changes = describe_changes(base_docs, head_docs)
        # To the gate, a brand-new category file is one change and a maintainer's business.
        # To a reader it is however many resources it brings, so the changelog expands it —
        # otherwise nine new entries appear as a single line about a heading.
        expanded = []
        for change in changes:
            if change["kind"] in ("category-added", "category-removed"):
                source = head_docs if change["kind"] == "category-added" else base_docs
                kind = "added" if change["kind"] == "category-added" else "removed"
                entries = (source.get(change["file"]) or {}).get("entries", [])
                expanded += [{"kind": kind, "file": change["file"], "entry": entry}
                             for entry in entries] or [change]
            else:
                expanded.append(change)
        for change in expanded:
            doc = head_docs.get(change["file"]) or base_docs.get(change["file"]) or {}
            change["category"] = doc.get("category") or change["file"].replace(".json", "")
        commit["changes"] = expanded
    return [c for c in commits if c["changes"]]


def render_feed(commits, lastmod):
    """Atom, so a reader can subscribe to a directory that grows a few entries a week."""
    if not commits:
        updated = "%sT00:00:00Z" % lastmod
    else:
        updated = "%sT00:00:00Z" % max(c["date"] for c in commits)
    out = []
    a = out.append
    a('<?xml version="1.0" encoding="utf-8"?>')
    a('<feed xmlns="http://www.w3.org/2005/Atom">')
    a("  <title>Free for Creators — new resources</title>")
    a("  <subtitle>Free assets added to the directory, with recorded licence claims, "
      "attribution and monetization terms each one carries.</subtitle>")
    a('  <link rel="alternate" type="text/html" href="%s"/>' % PAGES_URL)
    a('  <link rel="self" type="application/atom+xml" href="%sfeed.xml"/>' % PAGES_URL)
    a("  <id>%sfeed.xml</id>" % PAGES_URL)
    a("  <updated>%s</updated>" % updated)
    a("  <author><name>Free for Creators</name></author>")
    for commit in commits[:FEED_ENTRIES]:
        url = "https://github.com/%s/commit/%s" % (REPO, commit["sha"])
        a("  <entry>")
        a("    <title>%s</title>" % esc(feed_entry_title(commit["changes"])))
        a("    <id>%s</id>" % url)
        a('    <link rel="alternate" type="text/html" href="%s"/>' % url)
        a("    <updated>%sT00:00:00Z</updated>" % commit["date"])
        body = "\n".join("- %s" % change_sentence(c) for c in commit["changes"])
        a('    <content type="text">%s</content>' % esc(body))
        a("  </entry>")
    a("</feed>")
    return "\n".join(out) + "\n"


def render_changelog(commits, total, lastmod):
    out = []
    a = out.append
    a("<!doctype html>")
    a('<html lang="en">')
    a("<head>")
    a('<meta charset="utf-8">')
    a('<meta name="viewport" content="width=device-width, initial-scale=1">')
    a("<title>What&#39;s new — Free for Creators</title>")
    a('<meta name="description" content="Every resource added, corrected or removed from the '
      'directory, newest first.">')
    a('<link rel="canonical" href="%schangelog.html">' % PAGES_URL)
    a('<link rel="alternate" type="application/atom+xml" href="feed.xml">')
    a('<meta name="robots" content="index,follow">')
    a("<style>%s</style>" % CSS)
    a("</head>")
    a("<body>")
    a('<a class="skip" href="#main">Skip to the changes</a>')
    a('<header><h1>What&#39;s new</h1>')
    a('<p class="lede">Every entry added, corrected or removed, newest first — derived from the '
      'commits that touched <code>data/</code>, so it cannot drift from the directory. '
      '%d entries across %d categories today.</p>' % (total, len(CATEGORY_ORDER)))
    a('<p><a href="index.html">Interactive directory</a> · <a href="all.html">All %d in one '
      'table</a> · <a href="feed.xml">Atom feed</a> · <a href="../llms.txt">llms.txt</a></p>'
      % total)
    a("</header>")
    a('<main id="main">')
    if not commits:
        a("<p>The history is unavailable in this checkout (a shallow clone has no log for "
          "<code>data/</code>). The directory itself is unaffected.</p>")
    for commit in commits:
        url = "https://github.com/%s/commit/%s" % (REPO, commit["sha"])
        a("<section>")
        a('<h2><time datetime="%s">%s</time></h2>' % (commit["date"], commit["date"]))
        a('<ul class="changes">')
        for change in commit["changes"]:
            a("<li>%s</li>" % esc(change_sentence(change)))
        a("</ul>")
        a('<p class="meta"><a href="%s">%s</a></p>' % (url, esc(commit["subject"][:90])))
        a("</section>")
    a("</main>")
    a('<footer><p>Generated from git history by <code>scripts/build_site.py</code> — do not '
      'edit by hand. Last data change: %s.</p></footer>' % lastmod)
    a("</body>")
    a("</html>")
    return "\n".join(out) + "\n"


def check_cat_colors(index_html, slugs):
    """Every category slug must have a colour in site/index.html's CAT_COLORS map."""
    m = re.search(r"const CAT_COLORS = \{(.*?)\};", index_html, re.S)
    if not m:
        return ["could not find `const CAT_COLORS` in site/index.html"]
    have = set(re.findall(r'"([a-z0-9-]+)"\s*:', m.group(1)))
    problems = []
    missing = [s for s in slugs if s not in have]
    if missing:
        problems.append("site/index.html CAT_COLORS is missing slug(s): %s" % ", ".join(missing))
    unknown = sorted(have - set(slugs))
    if unknown:
        problems.append("site/index.html CAT_COLORS has slug(s) not in CATEGORY_ORDER: %s" % ", ".join(unknown))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="payload output directory (default: site/data)")
    ap.add_argument("--check", action="store_true",
                    help="local convenience: fail if the site/ preview is stale. Not a CI gate.")
    ap.add_argument("--skip-color-check", action="store_true", help="do not verify CAT_COLORS coverage")
    args = ap.parse_args()

    categories = load_categories()
    total = sum(len(c["entries"]) for c in categories)
    notes = load_notes(categories)
    lastmod = data_lastmod()
    commits = data_history()
    pages = {
        ALL_HTML: render_all_html(categories, total, lastmod, notes),
        ALL_HTML_ZH: render_all_html(categories, total, lastmod, notes, lang="zh"),
        SITEMAP: render_sitemap(lastmod),
        CHANGELOG: render_changelog(commits, total, lastmod),
        FEED: render_feed(commits, lastmod),
    }
    payload = payloads(categories, notes)

    # The one gate that can fail CI: a hand-maintained map drifting from CATEGORY_ORDER.
    problems = []
    if not args.skip_color_check:
        problems += check_cat_colors((SITE_DIR / "index.html").read_text(encoding="utf-8"), CATEGORY_ORDER)
    if problems:
        for p in problems:
            print("ERROR: %s" % p, file=sys.stderr)
        sys.exit(1)
    print("CAT_COLORS covers all %d category slugs." % len(CATEGORY_ORDER))

    out_dir = Path(args.out)
    if args.check:
        stale = []
        for path, content in pages.items():
            current = path.read_text(encoding="utf-8") if path.exists() else None
            if current is None:
                stale.append("%s (missing)" % path.name)
            elif current != content:
                stale.append("%s (differs)" % path.name)
        for name, content in sorted(payload.items()):
            path = out_dir / name
            if not path.exists():
                stale.append("%s (missing)" % name)
            elif path.read_text(encoding="utf-8") != content:
                stale.append("%s (differs)" % name)
        img_current = SOCIAL_PNG.read_bytes() if SOCIAL_PNG.exists() else None
        if img_current != SOCIAL_PNG_SRC.read_bytes():
            stale.append("%s (missing or differs from assets/)" % SOCIAL_PNG.name)
        if out_dir.is_dir():
            stale += ["%s (unexpected)" % p.name for p in sorted(out_dir.glob("*.json")) if p.name not in payload]
        if stale:
            print("Local site/ preview is stale: %s\n       Run: python3 scripts/build_site.py"
                  % ", ".join(stale), file=sys.stderr)
            sys.exit(1)
        print("Local site/ preview is up to date (%d entries, lastmod %s)." % (total, lastmod))
        return

    for path, content in pages.items():
        path.write_text(content, encoding="utf-8")
        print("Wrote %s" % path)
    shutil.copyfile(SOCIAL_PNG_SRC, SOCIAL_PNG)
    print("Copied %s -> %s (og:image payload)" % (SOCIAL_PNG_SRC.name, SOCIAL_PNG.name))
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in sorted(payload.items()):
        (out_dir / name).write_text(content, encoding="utf-8")
    # Drop leftovers from removed categories. Match on the full file name — `p.stem`
    # never equals a payload key (which carries ".json") and would delete everything.
    for extra in sorted(p for p in out_dir.glob("*.json") if p.name not in payload):
        extra.unlink()
    print("Wrote %d payload files to %s (%d entries)" % (len(payload), out_dir, total))


if __name__ == "__main__":
    main()
