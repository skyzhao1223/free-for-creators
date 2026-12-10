#!/usr/bin/env python3
"""Build README.md (English) and README.zh-CN.md (Chinese) from data/*.json,
and validate every entry.

Usage:
    python3 scripts/build_readme.py                # regenerate both READMEs
    python3 scripts/build_readme.py --check        # CI mode: fail if any README is out of sync
    python3 scripts/build_readme.py --validate-only
    python3 scripts/build_readme.py --description  # print the repo description for the current data/

Data lives in data/<slug>.json; the READMEs are generated, so edit the JSON, not the Markdown.
Chinese rendering uses the optional *_zh fields and falls back to English when absent.
Stdlib only (Python >= 3.9). License: CC0.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# scripts/ on the path so `import experiences` works whether this file is executed or
# imported. The field-notes store lives outside data/*.json deliberately: load_categories()
# below reads every data/*.json as a category file. See scripts/experiences.py.
sys.path.insert(0, str(ROOT / "scripts"))
from experiences import DISCUSSIONS, ISSUE_FORM, load_notes  # noqa: E402
from sync_contributors import handles as contributor_handles, load_contributors  # noqa: E402

OUTPUTS = {
    "en": ROOT / "README.md",
    "zh": ROOT / "README.zh-CN.md",
}

# The hero banner / social preview are rendered from this HTML by headless Chrome
# (see CONTRIBUTING.md). Its two counts are derived facts, so they are stamped here
# and checked by CI — the banner used to advertise 148 assets while the data had 158.
ASSET_HTML = ROOT / "assets" / "social-preview.html"
ASSET_SAMPLE_ROWS = 4  # rows drawn in the mock table card; the footer says "+ N more"

# Used for CI badges and the Star History embed.
# NOTE: update this (and .github/ISSUE_TEMPLATE/config.yml) if the repo lives elsewhere.
REPO = "skyzhao1223/free-for-creators"
PAGES_URL = "https://skyzhao1223.github.io/free-for-creators/"

# GitHub shows the repo description in search results, topic pages and link previews,
# and it carries the entry count — so it goes stale on every data/ change (it once
# advertised 158 while the READMEs said 172). Generated from the same source of truth;
# the sync-description job in ci.yml PATCHes it back on push to main. Limit: 350 chars.
REPO_DESCRIPTION = (
    "🎁 License-documented free assets for creators — {total} resources for music, SFX, "
    "footage, photos, fonts, icons, palettes, LUTs, mockups & 3D, each tagged with attribution and "
    "monetization rules. Weekly CI link-check. "
    "许可透明的创作者免费素材清单（中英双语）。"
)


def repo_description(total):
    desc = REPO_DESCRIPTION.format(total=total)
    if len(desc) > 350:
        raise SystemExit("repo description is %d chars — GitHub's limit is 350" % len(desc))
    return desc

# Order in which categories appear in the README.
CATEGORY_ORDER = [
    "music",
    "sound-effects",
    "stock-footage",
    "stock-photos",
    "fonts",
    "graphics-icons",
    "colors",
    "video-production",
    "mockups-templates",
    "3d-assets",
    "search-engines",
]

# The field list and every enum are READ FROM schema/entry.schema.json instead of being
# restated here. The schema used to be "editor aid" while this file held the real
# contract, so the two could disagree silently (and did: the schema forbade unknown
# top-level keys and >160-char descriptions, neither of which was enforced).
SCHEMA_PATH = ROOT / "schema" / "entry.schema.json"


def _load_contract(path=SCHEMA_PATH):
    schema = json.loads(Path(path).read_text(encoding="utf-8"))
    entry = schema["definitions"]["entry"]
    props = entry["properties"]
    required = tuple(entry["required"])
    optional = tuple(k for k in props if k not in required)
    enums = {k: set(v["enum"]) for k, v in props.items() if "enum" in v}
    return schema, required, optional, enums


SCHEMA, REQUIRED_ENTRY_FIELDS, OPTIONAL_ENTRY_FIELDS, _ENUMS = _load_contract()
ENTRY_PROPS = SCHEMA["definitions"]["entry"]["properties"]
# Every boolean the schema declares is type-checked, so a new flag needs no new code.
BOOL_FIELDS = {k for k, v in ENTRY_PROPS.items() if v.get("type") == "boolean"}
ATTRIBUTION_VALUES = _ENUMS["attribution"]
MONETIZATION_VALUES = _ENUMS["monetization"]
SIGNUP_VALUES = _ENUMS["signup"]
# Controlled license classes. The free-text `license` field is for humans; this one
# drives the "At a glance" stats and the website's CC0 filter (no regex guessing).
LICENSE_FAMILY_VALUES = _ENUMS["license_family"]
MAX_DESCRIPTION = SCHEMA["definitions"]["entry"]["properties"]["description"]["maxLength"]
MAX_DESCRIPTION_ZH = SCHEMA["definitions"]["entry"]["properties"]["description_zh"]["maxLength"]

# CONTRIBUTING.md: "no affiliate links, no tracking parameters". These used to be
# unenforced — a utm_ tag would have sailed through CI.
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "gclid", "fbclid", "igshid", "mc_cid", "mc_eid", "s_kwcid", "twclid", "msclkid",
    "ref", "ref_src", "referer", "aff", "affiliate", "aff_id", "partner",
}


def url_key(url):
    """Normalise a URL for duplicate detection.

    Lowercases scheme and host, drops a leading 'www.' and the trailing slash. The
    query string is KEPT on purpose: for a couple of entries it is the only thing
    separating two legitimate rows (kenney.nl/assets vs kenney.nl/assets?type=audio).
    Before this, `https://www.fonts.google.com/` and a `?utm_source=x` variant both
    slipped past the uniqueness check that CONTRIBUTING.md advertises.
    """
    p = urlsplit(url.strip())
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return urlunsplit((p.scheme.lower(), host, p.path.rstrip("/") or "/", p.query, ""))


ATTR_DISPLAY = {
    "en": {"required": "\u2705 Required", "not-required": "\u2014", "varies": "\u2753 Varies"},
    "zh": {"required": "\u2705 \u9700\u7f72\u540d", "not-required": "\u2014", "varies": "\u2753 \u9010\u9879\u800c\u5b9a"},
}
MON_DISPLAY = {
    "en": {
        "allowed": "\U0001f49a Allowed",
        "conditional": "\u26a0\ufe0f Conditional",
        "varies": "\u2753 Varies",
        "not-allowed": "\U0001f6ab Not allowed",
    },
    "zh": {
        "allowed": "\U0001f49a \u53ef\u5546\u7528",
        "conditional": "\u26a0\ufe0f \u6709\u6761\u4ef6",
        "varies": "\u2753 \u9010\u9879\u800c\u5b9a",
        "not-allowed": "\U0001f6ab \u7981\u6b62\u5546\u7528",
    },
}
SIGNUP_DISPLAY = {
    "en": {"required": "\U0001f511 Yes", "not-required": "\u2014", "optional": "Optional", "unknown": "\u2753"},
    "zh": {"required": "\U0001f511 \u9700\u6ce8\u518c", "not-required": "\u2014", "optional": "\u53ef\u9009", "unknown": "\u2753"},
}

T = {
    "en": {
        "lang_switch": "<strong>English</strong> | <a href=\"README.zh-CN.md\">\u7b80\u4f53\u4e2d\u6587</a>",
        "title": "# \U0001f381 Free for Creators",
        "tagline": "> \"Free\" on an asset site rarely says whether it is free for a monetized video, a client project or a shipped game. This directory records that, for every entry. {total} resources in {ncat} categories.",
        "glance": "**At a glance:** {monetizable} entries are 💚 safe for monetized content · {no_attribution} need ➖ no attribution · {no_signup} need 🔓 no account · {open} are entirely CC0 / public domain · {open_mixed} more mix in CC0 items (filter per asset).",
        "provenance": "**Licence provenance:** {license_recorded} entries have a recorded check date and source; {license_unrecorded} do not. Weekly link checks confirm reachability, not licence terms. The website shows each entry's record or marks it as unrecorded.",
        "questions_intro": "Every entry answers three questions that decide whether a free asset is actually usable:",
        "q1": "1. **What is the license?** \u2192 the *License* column",
        "q2": "2. **Do I have to credit anyone?** \u2192 the *Attribution* column",
        "q3": "3. **Can I use it in monetized content?** \u2192 the *Monetization* column",
        "ci_line": "A weekly GitHub Action link-checks every URL and files an issue on a dead one. The entries live as JSON in [`data/`](data), released under CC0.",
        "website_line": "\U0001f310 **[Browse the interactive directory](https://skyzhao1223.github.io/free-for-creators/)**: search and filter by license, attribution and monetization. No JavaScript? Use the [static table](%sall.html) or [简体中文静态表](%sall.zh-CN.html)." % (PAGES_URL, PAGES_URL),
        "disclaimer": "> \u26a0\ufe0f **Disclaimer** \u2014 Licenses change and this list is maintained by volunteers. It is not legal advice. Always verify the current license on the source website before publishing, especially for monetized or client work.",
        "legend_title": "## Legend",
        "legend_header": "| Symbol | Meaning |",
        "legend": [
            "| \U0001f49a Allowed | Safe for monetized/commercial content under the listed license |",
            "| \u26a0\ufe0f Conditional | Allowed only under conditions (credit, free-tier limits, specific platforms) |",
            "| \u2753 Varies | License differs per item \u2014 check each asset |",
            "| \U0001f6ab Not allowed | Not free for commercial/monetized use |",
            "| \u2705 Required | You must credit the author/source |",
            "| \U0001f511 Yes | A (free) account is needed to download |",
        ],
        "toc_title": "## Table of Contents",
        "toc_suffix": "{n} resources",
        "related_anchor": "Related Lists",
        "contributing_anchor": "Contributing",
        "table_header": "| Resource | About | License | Attribution | Monetization | Sign-up |",
        "related_title": "## Related Lists",
        "related": [
            "- [public-apis](https://github.com/public-apis/public-apis) \u2014 free APIs for software projects",
            "- [free-for-dev](https://github.com/ripienaar/free-for-dev) \u2014 free SaaS/PaaS/IaaS tiers for developers",
            "- [awesome-stock-resources](https://github.com/neutraltone/awesome-stock-resources) \u2014 classic stock photo/video collection",
            "- [magictools](https://github.com/ellisonleao/magictools) \u2014 game development resources; the maintained list GameDev-Resources forked from",
            "- [design-resources-for-developers](https://github.com/bradtraversy/design-resources-for-developers) \u2014 design resources for developers",
        ],
        "notes_title": "## Creator field notes",
        "notes_anchor": "Creator field notes",
        "notes_intro": "*First-hand write-ups from people who actually used these sites: what they made, what the licence looked like in practice, what went wrong. Every note links to the thread it came from.*",
        "notes_empty": "*No field notes yet — yours could be the first. Used something on this list? [Share your experience](%s): what you made, whether the licence held up in practice, what you would tell the next creator. A maintainer reads the thread and publishes it here, credited to you.*",
        "notes_cta": "*Used something on this list? [Share your experience](%s) — a maintainer reads the thread and publishes it here, credited to you. Prefer to talk it through first? [Discussions](%s).*",
        "contributors_title": "## Contributors",
        "contributors_anchor": "Contributors",
        "links_line": "*Links last verified {date}: {ok} ok \u00b7 {blocked} need a browser \u00b7 {broken} broken.*",
        "contributors_intro": "Thanks to everyone whose suggestion or pull request landed here:",
        "contributors_outro": "A suggestion is credited next to the entry it added. The author of a merged pull request is credited automatically — from [`contributors.json`](contributors.json) and beside the entry the pull request added — and corrections are credited in the issue or PR that landed them. See [CONTRIBUTING.md](CONTRIBUTING.md) to join the list.",
        "contributing_title": "## Contributing",
        "contributing": "Found a great free resource? Spot a dead link or an outdated license? Please open a PR or use the issue templates \u2014 see [CONTRIBUTING.md](CONTRIBUTING.md). Entries are added to the JSON files in [`data/`](data); both READMEs are generated automatically. Not sure whether a resource fits your use case? Ask in [Discussions](https://github.com/skyzhao1223/free-for-creators/discussions).",
        "star_title": "## Star History",
        "license_title": "## License",
        "license_body": "To the extent possible under law, the contributors waive all copyright and related rights to this collection under [CC0 1.0](LICENSE). Fork it, mirror it, build on it \u2014 no strings attached.",
        "footer": "*If this list ever saved you from a copyright claim, consider dropping a \u2b50 \u2014 it helps other creators find it.*",
    },
    "zh": {
        "lang_switch": "<a href=\"README.md\">English</a> | <strong>\u7b80\u4f53\u4e2d\u6587</strong>",
        "title": "# \U0001f381 Free for Creators \u00b7 \u521b\u4f5c\u8005\u514d\u8d39\u7d20\u6750\u6e05\u5355",
        "tagline": "> 素材站上的「免费」很少说清：能否用在有广告收益的视频、客户项目或已发行的游戏里。这份目录把这件事逐条记录了下来。{ncat} 个分类、{total} 个资源。",
        "glance": "**一眼看数据**：{monetizable} 条 💚 可直接用于货币化内容 · {no_attribution} 条 ➖ 无需署名 · {no_signup} 条 🔓 无需注册 · {open} 条整站属 CC0 / 公有领域 · 另有 {open_mixed} 条含 CC0 素材（需逐项筛选）。",
        "provenance": "**许可核验记录**：{license_recorded} 条有核验日期与来源，{license_unrecorded} 条尚未记录。每周链接检查仅确认可访问性，不核实许可条款；网站逐条展示核验记录或标为未记录。",
        "questions_intro": "\u6bcf\u6761\u8d44\u6e90\u90fd\u56de\u7b54\u4e86\u51b3\u5b9a\u300c\u514d\u8d39\u300d\u7d20\u6750\u80fd\u5426\u653e\u5fc3\u7528\u7684\u4e09\u4e2a\u95ee\u9898\uff1a",
        "q1": "1. **\u8bb8\u53ef\u534f\u8bae\u662f\u4ec0\u4e48\uff1f** \u2192 \u770b\u300c\u8bb8\u53ef\u300d\u5217",
        "q2": "2. **\u662f\u5426\u9700\u8981\u7f72\u540d\uff1f** \u2192 \u770b\u300c\u7f72\u540d\u300d\u5217",
        "q3": "3. **\u80fd\u5426\u7528\u4e8e\u5df2\u8d27\u5e01\u5316/\u5546\u4e1a\u5185\u5bb9\uff1f** \u2192 \u770b\u300c\u5546\u7528\u300d\u5217",
        "ci_line": "GitHub Action 每周检查全部链接，发现死链自动开 issue。所有条目以 JSON 存于 [`data/`](data)，采用 CC0 发布。",
        "website_line": "\U0001f310 **[打开交互式目录网站](https://skyzhao1223.github.io/free-for-creators/)**：支持搜索，并按许可、署名、商用条件筛选。不想开 JavaScript？见[中文静态表](%sall.zh-CN.html)或 [English static table](%sall.html)。" % (PAGES_URL, PAGES_URL),
        "disclaimer": "> \u26a0\ufe0f **\u514d\u8d23\u58f0\u660e** \u2014 \u8bb8\u53ef\u6761\u6b3e\u4f1a\u53d8\uff0c\u672c\u6e05\u5355\u7531\u5fd7\u613f\u8005\u7ef4\u62a4\uff0c\u4e0d\u6784\u6210\u6cd5\u5f8b\u5efa\u8bae\u3002\u53d1\u5e03\u524d\uff08\u5c24\u5176\u662f\u8d27\u5e01\u5316\u6216\u5546\u5355\u5185\u5bb9\uff09\u8bf7\u52a1\u5fc5\u5230\u6e90\u7ad9\u6838\u5bf9\u6700\u65b0\u8bb8\u53ef\u3002",
        "legend_title": "## \u56fe\u4f8b",
        "legend_header": "| \u56fe\u6807 | \u542b\u4e49 |",
        "legend": [
            "| \U0001f49a \u53ef\u5546\u7528 | \u6309\u6240\u5217\u8bb8\u53ef\uff0c\u53ef\u5b89\u5168\u7528\u4e8e\u8d27\u5e01\u5316/\u5546\u4e1a\u5185\u5bb9 |",
            "| \u26a0\ufe0f \u6709\u6761\u4ef6 | \u4ec5\u5728\u6ee1\u8db3\u6761\u4ef6\u65f6\u53ef\u7528\uff08\u7f72\u540d\u3001\u514d\u8d39\u989d\u5ea6\u3001\u7279\u5b9a\u5e73\u53f0\uff09 |",
            "| \u2753 \u9010\u9879\u800c\u5b9a | \u7ad9\u5185\u5404\u8d44\u6e90\u8bb8\u53ef\u4e0d\u540c\u2014\u2014\u9010\u4e2a\u6838\u5bf9 |",
            "| \U0001f6ab \u7981\u6b62\u5546\u7528 | \u4e0d\u53ef\u514d\u8d39\u7528\u4e8e\u5546\u4e1a/\u8d27\u5e01\u5316\u5185\u5bb9 |",
            "| \u2705 \u9700\u7f72\u540d | \u5fc5\u987b\u6ce8\u660e\u4f5c\u8005/\u6765\u6e90 |",
            "| \U0001f511 \u9700\u6ce8\u518c | \u4e0b\u8f7d\u9700\u8981\uff08\u514d\u8d39\uff09\u8d26\u53f7 |",
        ],
        "toc_title": "## \u76ee\u5f55",
        "toc_suffix": "{n} \u4e2a\u8d44\u6e90",
        "related_anchor": "\u76f8\u5173\u6e05\u5355",
        "contributing_anchor": "\u53c2\u4e0e\u8d21\u732e",
        "table_header": "| \u8d44\u6e90 | \u7b80\u4ecb | \u8bb8\u53ef | \u7f72\u540d | \u5546\u7528 | \u6ce8\u518c |",
        "related_title": "## \u76f8\u5173\u6e05\u5355",
        "related": [
            "- [public-apis](https://github.com/public-apis/public-apis) \u2014 \u8f6f\u4ef6\u9879\u76ee\u53ef\u7528\u7684\u514d\u8d39 API",
            "- [free-for-dev](https://github.com/ripienaar/free-for-dev) \u2014 \u9762\u5411\u5f00\u53d1\u8005\u7684\u514d\u8d39 SaaS/PaaS/IaaS \u989d\u5ea6",
            "- [awesome-stock-resources](https://github.com/neutraltone/awesome-stock-resources) \u2014 \u7ecf\u5178\u56fe\u5e93/\u89c6\u9891\u7d20\u6750\u5408\u96c6",
            "- [magictools](https://github.com/ellisonleao/magictools) \u2014 \u6e38\u620f\u5f00\u53d1\u8d44\u6e90\uff1bGameDev-Resources \u7684\u4e0a\u6e38\uff0c\u4ecd\u5728\u7ef4\u62a4",
            "- [design-resources-for-developers](https://github.com/bradtraversy/design-resources-for-developers) \u2014 \u9762\u5411\u5f00\u53d1\u8005\u7684\u8bbe\u8ba1\u8d44\u6e90",
        ],
        "notes_title": "## 创作者使用经历",
        "notes_anchor": "创作者使用经历",
        "notes_intro": "*来自真正用过这些站的人：做了什么、许可在实操里到底是什么情况、踩了哪些坑。每条都附上它来自的讨论链接。*",
        "notes_empty": "*还没有人分享——第一条可以是你。用过清单里的资源？[写下你的使用经历](%s)：做了什么、许可靠不靠得住、有什么想提醒下一个创作者的。维护者读过之后再收录到这里，并署上你的 GitHub 用户名。*",
        "notes_cta": "*用过清单里的资源？[写下你的使用经历](%s) —— 维护者读过之后再收录，并署上你的 GitHub 用户名。想先聊聊？去 [Discussions](%s)。*",
        "contributors_title": "## \u8d21\u732e\u8005",
        "contributors_anchor": "\u8d21\u732e\u8005",
        "links_line": "*\u94fe\u63a5\u6700\u8fd1\u6821\u9a8c\u4e8e {date}\uff1a{ok} \u6b63\u5e38 \u00b7 {blocked} \u9700\u4eba\u5de5\u786e\u8ba4 \u00b7 {broken} \u6b7b\u94fe\u3002*",
        "contributors_intro": "感谢提供资源、提交 PR 的人：",
        "contributors_outro": "投稿者的名字会出现在对应条目旁；合并过 PR 的人会自动记录在 [`contributors.json`](contributors.json) 里，并署在它新增的条目旁；纠正与死链修复则以对应 issue / PR 为凭。想加入这份名单，请看 [CONTRIBUTING.md](CONTRIBUTING.md)。",
        "contributing_title": "## \u53c2\u4e0e\u8d21\u732e",
        "contributing": "\u53d1\u73b0\u597d\u8d44\u6e90\uff1f\u9047\u5230\u6b7b\u94fe\u6216\u8bb8\u53ef\u8fc7\u671f\uff1f\u6b22\u8fce\u63d0 PR \u6216\u4f7f\u7528 Issue \u6a21\u677f\uff0c\u8be6\u89c1 [CONTRIBUTING.md](CONTRIBUTING.md)\u3002\u6761\u76ee\u6dfb\u52a0\u5728 [`data/`](data) \u7684 JSON \u4e2d\uff0c\u4e24\u4efd README \u5747\u81ea\u52a8\u751f\u6210\u3002想确认某个资源是否适合你的使用场景？欢迎到 [Discussions](https://github.com/skyzhao1223/free-for-creators/discussions) 提问。",
        "star_title": "## Star \u5386\u53f2",
        "license_title": "## \u8bb8\u53ef",
        "license_body": "\u5728\u6cd5\u5f8b\u5141\u8bb8\u7684\u6700\u5927\u8303\u56f4\u5185\uff0c\u8d21\u732e\u8005\u4f9d\u636e [CC0 1.0](LICENSE) \u653e\u5f03\u5bf9\u672c\u5408\u96c6\u7684\u5168\u90e8\u7248\u6743\u53ca\u76f8\u5173\u6743\u5229\u3002\u968f\u610f Fork\u3001\u955c\u50cf\u3001\u4e8c\u6b21\u521b\u4f5c\u2014\u2014\u65e0\u4efb\u4f55\u9644\u52a0\u6761\u4ef6\u3002",
        "footer": "*\u5982\u679c\u8fd9\u4efd\u6e05\u5355\u66fe\u5e2e\u4f60\u907f\u5f00\u4e00\u6b21\u7248\u6743\u7d22\u8d54\uff0c\u6b22\u8fce\u70b9\u4e2a \u2b50\uff0c\u8ba9\u66f4\u591a\u521b\u4f5c\u8005\u627e\u5230\u5b83\u3002*",
    },
}


def fail(errors):
    for e in errors:
        print("ERROR: %s" % e, file=sys.stderr)
    sys.exit(1)


def load_categories():
    """Load and validate every data file. Returns list of category dicts in CATEGORY_ORDER."""
    errors = []
    warnings = []
    by_slug = {}
    for path in sorted(DATA_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append("%s: invalid JSON (%s)" % (path.name, e))
            continue
        slug = data.get("slug")
        if not slug:
            errors.append("%s: missing 'slug'" % path.name)
            continue
        if slug != path.stem:
            errors.append("%s: slug '%s' does not match filename" % (path.name, slug))
        # The schema sets additionalProperties:false at the top level and gives slug a
        # pattern; neither was enforced before, so a typo'd top-level key passed CI.
        unknown_top = set(data) - set(SCHEMA["properties"])
        if unknown_top:
            errors.append("%s: unknown top-level key(s) %s" % (path.name, ", ".join(sorted(unknown_top))))
        slug_pattern = SCHEMA["properties"]["slug"].get("pattern")
        if slug_pattern and not re.match(slug_pattern, slug):
            errors.append("%s: slug '%s' does not match schema pattern %s" % (path.name, slug, slug_pattern))
        by_slug[slug] = (path, data)

    missing = [s for s in CATEGORY_ORDER if s not in by_slug]
    if missing:
        errors.append("data files missing for CATEGORY_ORDER slugs: %s" % ", ".join(missing))
    extra = [s for s in by_slug if s not in CATEGORY_ORDER]
    if extra:
        errors.append("data files not listed in CATEGORY_ORDER: %s (add them to scripts/build_readme.py)" % ", ".join(extra))

    seen_urls = {}
    categories = []
    for slug in CATEGORY_ORDER:
        if slug not in by_slug:
            continue
        path, data = by_slug[slug]
        for field in SCHEMA["required"]:
            if field not in data:
                errors.append("%s: missing field '%s'" % (path.name, field))
        # Category-document fields, not entry fields: a top-level `description_zh` here is the
        # category's own line. The entry-level one of the same name is optional and warned
        # about by check_entry.py instead, which owns the entry-quality warnings.
        for field in ("category_zh", "description_zh"):
            if field not in data:
                warnings.append("%s: missing '%s' (zh README falls back to English)" % (path.name, field))
        entries = data.get("entries", [])
        if not isinstance(entries, list) or not entries:
            errors.append("%s: 'entries' must be a non-empty list" % path.name)
            entries = []
        for i, e in enumerate(entries):
            where = "%s: entry #%d (%s)" % (path.name, i + 1, e.get("name", "?"))
            unknown = set(e.keys()) - set(REQUIRED_ENTRY_FIELDS) - set(OPTIONAL_ENTRY_FIELDS)
            if unknown:
                errors.append("%s: unknown field(s) %s" % (where, ", ".join(sorted(unknown))))
            for field in REQUIRED_ENTRY_FIELDS:
                if not e.get(field):
                    errors.append("%s: missing required field '%s'" % (where, field))
            if e.get("attribution") and e["attribution"] not in ATTRIBUTION_VALUES:
                errors.append("%s: attribution '%s' not in %s" % (where, e["attribution"], sorted(ATTRIBUTION_VALUES)))
            if e.get("monetization") and e["monetization"] not in MONETIZATION_VALUES:
                errors.append("%s: monetization '%s' not in %s" % (where, e["monetization"], sorted(MONETIZATION_VALUES)))
            if "signup" in e and e["signup"] not in SIGNUP_VALUES:
                errors.append("%s: signup '%s' not in %s" % (where, e["signup"], sorted(SIGNUP_VALUES)))
            if e.get("license_family") and e["license_family"] not in LICENSE_FAMILY_VALUES:
                errors.append("%s: license_family '%s' not in %s" % (where, e["license_family"], sorted(LICENSE_FAMILY_VALUES)))
            for field in sorted(BOOL_FIELDS & set(e)):
                if not isinstance(e[field], bool):
                    errors.append("%s: '%s' must be a boolean" % (where, field))
            submitted_by = e.get("submitted_by")
            if submitted_by is not None and not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]*$", str(submitted_by)):
                errors.append("%s: submitted_by '%s' is not a bare GitHub username" % (where, submitted_by))
            if e.get("contains_cc0") and e.get("license_family") != "mixed":
                errors.append("%s: contains_cc0 is true but license_family is %r; a site that "
                              "mixes CC0 items in with others is 'mixed' by definition"
                              % (where, e.get("license_family")))
            # Cross-field coherence: the family must agree with the monetization column. Each
            # rule here is also an if/then in schema/entry.schema.json (see check_entry.py's
            # check_coherence, which enforces the same set).
            fam, mon = e.get("license_family"), e.get("monetization")
            if fam == "noncommercial" and mon != "not-allowed":
                errors.append("%s: license_family is 'noncommercial' but monetization is %r; "
                              "a non-commercial licence cannot permit commercial use" % (where, mon))
            if mon == "not-allowed" and fam != "noncommercial":
                errors.append("%s: monetization is 'not-allowed' but license_family is %r; "
                              "only a non-commercial licence forbids monetized use" % (where, fam))
            if fam == "cc0" and e.get("attribution") == "required":
                errors.append("%s: license_family is 'cc0' but attribution is 'required'; CC0 "
                              "waives attribution, so one of the two is wrong" % where)
            url = e.get("url", "")
            if url:
                if not url.startswith("https://"):
                    errors.append("%s: url must start with https:// (%s)" % (where, url))
                parts = urlsplit(url)
                if parts.fragment:
                    errors.append("%s: url must not contain a fragment '#%s' (%s)" % (where, parts.fragment, url))
                tracking = sorted({k.lower() for k, _ in parse_qsl(parts.query)} & TRACKING_PARAMS)
                if tracking:
                    errors.append("%s: url has tracking/affiliate parameter(s) %s (%s)"
                                  % (where, ", ".join(tracking), url))
                key = url_key(url)
                if key in seen_urls:
                    errors.append("%s: duplicate url — also used by %s" % (where, seen_urls[key]))
                else:
                    seen_urls[key] = "'%s' (%s)" % (e.get("name", "?"), url)
            # `or ""` rather than a default argument: a JSON null is not a string, and the
            # required-field loop has already reported it — crashing in len() would replace a
            # clear "missing required field" with a TypeError.
            desc = e.get("description") or ""
            if len(desc) > MAX_DESCRIPTION:
                # schema declares maxLength, so this is a hard error, not a warning
                errors.append("%s: description longer than %d chars (%d)" % (where, MAX_DESCRIPTION, len(desc)))
            desc_zh = e.get("description_zh") or ""
            if len(desc_zh) > MAX_DESCRIPTION_ZH:
                errors.append("%s: description_zh longer than %d chars (%d)" % (where, MAX_DESCRIPTION_ZH, len(desc_zh)))
            # No missing-description_zh warning here on purpose: this file's job is to make
            # the build fail on things that break it, and an English-only row does not break
            # the zh README — it falls back. check_entry.py warns about it, in one place, so
            # running both gates does not print the same warning twice.
            for field in REQUIRED_ENTRY_FIELDS + OPTIONAL_ENTRY_FIELDS:
                v = e.get(field)
                if isinstance(v, str) and "|" in v:
                    errors.append("%s: field '%s' contains '|' which breaks Markdown tables" % (where, field))
        categories.append(data)

    for w in warnings:
        print("WARNING: %s" % w, file=sys.stderr)
    if errors:
        fail(errors)
    return categories


def compute_stats(categories):
    """Aggregate counts for the 'At a glance' README line."""
    entries = [e for c in categories for e in c["entries"]]
    recorded = sum(bool(e.get("license_checked") and e.get("license_source")) for e in entries)
    return {
        "license_recorded": recorded,
        "license_unrecorded": len(entries) - recorded,
        "monetizable": sum(1 for e in entries if e["monetization"] == "allowed"),
        "no_attribution": sum(1 for e in entries if e["attribution"] == "not-required"),
        "no_signup": sum(1 for e in entries if e.get("signup") == "not-required"),
        # `open` counts entries whose *whole* catalogue is CC0/public domain.
        # Sites that merely host some CC0 items among mixed per-item licenses are
        # counted separately as `open_mixed` — the old regex over `license` text
        # lumped the two together and overstated the pure-CC0 figure.
        "open": sum(1 for e in entries if e.get("license_family") == "cc0"),
        "open_mixed": sum(1 for e in entries if e.get("contains_cc0")),
    }


def slugify(heading):
    """GitHub-style anchor slug for a heading.

    GitHub drops punctuation (keeping - and _), lowercases, and turns EACH
    space into a hyphen without collapsing runs — so 'Graphics & Icons'
    becomes 'graphics--icons'. CJK characters are kept as-is.
    """
    s = heading.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE)
    return s.replace(" ", "-")


def cat_name(c, lang):
    if lang == "zh":
        return c.get("category_zh") or c["category"]
    return c["category"]


def cat_desc(c, lang):
    if lang == "zh":
        return c.get("description_zh") or c["description"]
    return c["description"]


LINKCHECK_STATUS_PATH = ROOT / "linkcheck-status.json"


def linkcheck_status():
    """The weekly link check writes this file; the README badge reads it.

    Missing or unreadable simply means no badge — a contributor running the generator
    without a previous CI run should not get a traceback.
    """
    try:
        return json.loads(LINKCHECK_STATUS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def entry_row(e, lang):
    attr = ATTR_DISPLAY[lang]
    mon = MON_DISPLAY[lang]
    signup = SIGNUP_DISPLAY[lang]
    if lang == "zh" and e.get("description_zh"):
        desc = e["description_zh"]
    else:
        desc = e["description"]
    notes = None
    if e.get("notes"):
        notes = e["notes_zh"] if (lang == "zh" and e.get("notes_zh")) else e["notes"]
    desc = desc.replace("|", "\\|")
    if notes:
        desc += " _%s_" % notes.replace("|", "\\|")
    credit = ""
    if e.get("submitted_by"):
        credit = " <sup>[@%s](https://github.com/%s)</sup>" % (e["submitted_by"], e["submitted_by"])
    return "| [%s](%s)%s | %s | %s | %s | %s | %s |" % (
        e["name"].replace("|", "\\|"),
        e["url"],
        credit,
        desc,
        e["license"],
        attr[e["attribution"]],
        mon[e["monetization"]],
        signup.get(e.get("signup", "unknown"), "\u2753"),
    )


def notes_for(categories):
    """Published field notes as (note, entry) pairs, newest first.

    A note whose entry_url is not in the directory is dropped here rather than rendered;
    check_store() already fails CI on one, so this only guards a hand-edited checkout and
    the synthetic categories the tests render with.
    """
    index = {}
    for c in categories:
        for e in c["entries"]:
            index.setdefault(e["url"], e)
    pairs = [(n, index[n["entry_url"]]) for n in load_notes(categories) if n.get("entry_url") in index]
    pairs.sort(key=lambda p: (p[0]["date"], p[0]["id"]), reverse=True)
    return pairs


def render(categories, lang):
    t = T[lang]
    total = sum(len(c["entries"]) for c in categories)
    contributors = []
    seen_contributors = set()
    for c in categories:
        for e in c["entries"]:
            handle = (e.get("submitted_by") or "").strip()
            if handle and handle.lower() not in seen_contributors:
                seen_contributors.add(handle.lower())
                contributors.append(handle)
    # Authors of merged pull requests, collected by scripts/sync_contributors.py. The field
    # above still matters: a suggestion that arrived as an issue and was landed by somebody
    # else never has a pull request authored by the suggester to be credited from.
    for handle in contributor_handles(load_contributors()):
        if handle.lower() not in seen_contributors:
            seen_contributors.add(handle.lower())
            contributors.append(handle)
    lines = []
    a = lines.append

    a("<!-- This file is generated by scripts/build_readme.py from data/*.json \u2014 edit the JSON, then run the script (CI checks sync). -->")
    a("")
    a('<p align="center">')
    a('  <img src="assets/banner.webp" alt="Free for Creators: music, sound effects, footage, photos, fonts, icons, palettes, LUTs, mockups, 3D assets, search engines" width="860">')
    a("</p>")
    a("")
    a('<p align="center">%s</p>' % t["lang_switch"])
    a("")
    a(t["title"])
    a("")
    a('<p align="center">')
    a('  <a href="' + PAGES_URL + '"><img src="https://img.shields.io/badge/%F0%9F%8C%90_website-browse-success" alt="Website"></a>')
    a('  <a href="https://github.com/%s/actions/workflows/ci.yml"><img src="https://github.com/%s/actions/workflows/ci.yml/badge.svg" alt="CI"></a>' % (REPO, REPO))
    a('  <a href="https://github.com/%s/actions/workflows/linkcheck.yml"><img src="https://github.com/%s/actions/workflows/linkcheck.yml/badge.svg" alt="Link check"></a>' % (REPO, REPO))
    a('  <img src="https://img.shields.io/badge/resources-%d-blue" alt="%d resources">' % (total, total))
    a('  <img src="https://img.shields.io/badge/license-CC0-lightgrey" alt="License: CC0">')
    a('  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen" alt="PRs welcome">')
    a("</p>")
    a("")
    lc = linkcheck_status()
    if lc:
        broken = lc.get("broken", 0)
        a(t["links_line"].format(date=lc.get("date", "?"), ok=lc.get("ok", "?"),
                                 blocked=lc.get("blocked", "?"), broken=broken))
        a("")
    a(t["tagline"].format(total=total, ncat=len(categories)))
    a("")
    stats = compute_stats(categories)
    a(t["glance"].format(**stats))
    a("")
    a(t["provenance"].format(**stats))
    a("")
    a(t["questions_intro"])
    a("")
    a(t["q1"])
    a(t["q2"])
    a(t["q3"])
    a("")
    a(t["ci_line"])
    a("")
    a(t["website_line"])
    a("")
    a(t["disclaimer"])
    a("")
    a(t["legend_title"])
    a("")
    a(t["legend_header"])
    a("| --- | --- |")
    for row in t["legend"]:
        a(row)
    a("")
    a(t["toc_title"])
    a("")
    for c in categories:
        name = cat_name(c, lang)
        a("- [%s](#%s) \u2014 %s \u00b7 %s" % (name, slugify(name), t["toc_suffix"].format(n=len(c["entries"])), cat_desc(c, lang)))
    a("- [%s](#%s)" % (t["notes_anchor"], slugify(t["notes_anchor"])))
    a("- [%s](#%s)" % (t["related_anchor"], slugify(t["related_anchor"])))
    if contributors:
        a("- [%s](#%s)" % (t["contributors_anchor"], slugify(t["contributors_anchor"])))
    a("- [%s](#%s)" % (t["contributing_anchor"], slugify(t["contributing_anchor"])))
    a("")
    for c in categories:
        a("## %s" % cat_name(c, lang))
        a("")
        a("*%s*" % cat_desc(c, lang))
        a("")
        a(t["table_header"])
        a("| --- | --- | --- | --- | --- | --- |")
        for e in c["entries"]:
            a(entry_row(e, lang))
        a("")
    a(t["related_title"])
    a("")
    for row in t["related"]:
        a(row)
    a("")
    notes = notes_for(categories)
    a(t["notes_title"])
    a("")
    if notes:
        a(t["notes_intro"])
        a("")
        for note, entry in notes:
            tags = "".join(" · `%s`" % tag for tag in note.get("tags", []))
            a("- **[%s](%s)** — [%s](%s) · [@%s](https://github.com/%s) · %s%s"
              % (note["title"], note["evidence"], entry["name"], entry["url"],
                 note["author"], note["author"], note["date"], tags))
            a("  > %s" % note["body"])
        a("")
        a(t["notes_cta"] % (ISSUE_FORM, DISCUSSIONS))
    else:
        a(t["notes_empty"] % (ISSUE_FORM,))
    a("")
    if contributors:
        a(t["contributors_title"])
        a("")
        a(t["contributors_intro"])
        a("")
        for handle in contributors:
            a("- [@%s](https://github.com/%s)" % (handle, handle))
        a("")
        a(t["contributors_outro"])
        a("")
    a(t["contributing_title"])
    a("")
    a(t["contributing"])
    a("")
    a(t["star_title"])
    a("")
    a('<a href="https://star-history.com/#%s&Date">' % REPO)
    a("  <picture>")
    a('    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=%s&type=Date&theme=dark" />' % REPO)
    a('    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=%s&type=Date" width="600" />' % REPO)
    a("  </picture>")
    a("</a>")
    a("")
    a(t["license_title"])
    a("")
    a("[![CC0](https://licensebuttons.net/p/zero/1.0/88x31.png)](https://creativecommons.org/publicdomain/zero/1.0/)")
    a("")
    a(t["license_body"])
    a("")
    a("---")
    a("")
    a(t["footer"])
    a("")
    return "\n".join(lines)


def stamp_asset_counts(html, total):
    """Stamp the entry counts into assets/social-preview.html. Idempotent."""
    html = re.sub(r"<b>\d+ license-verified free assets</b>",
                  "<b>%d license-verified free assets</b>" % total, html)
    return re.sub(r"\+ <b>\d+ more</b>",
                  "+ <b>%d more</b>" % (total - ASSET_SAMPLE_ROWS), html)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="fail if any README is not in sync with data/")
    ap.add_argument("--validate-only", action="store_true", help="only validate data files")
    ap.add_argument("--description", action="store_true",
                    help="print the repo description for the current data/ (CI syncs it to GitHub)")
    args = ap.parse_args()

    categories = load_categories()
    total = sum(len(c["entries"]) for c in categories)
    if args.description:
        # stdout must stay pure — ci.yml captures it verbatim into the PATCH payload.
        print(repo_description(total))
        return
    print("Validated %d categories, %d entries." % (len(categories), total))
    if args.validate_only:
        return

    rendered = {lang: render(categories, lang) for lang in OUTPUTS}
    asset_current = ASSET_HTML.read_text(encoding="utf-8") if ASSET_HTML.exists() else None
    asset_wanted = stamp_asset_counts(asset_current, total) if asset_current is not None else None
    if args.check:
        bad = False
        for lang, path in OUTPUTS.items():
            current = path.read_text(encoding="utf-8") if path.exists() else None
            if current != rendered[lang]:
                bad = True
                print("ERROR: %s is out of sync with data/. Run: python3 scripts/build_readme.py" % path.name, file=sys.stderr)
                if current is None:
                    print("(%s does not exist)" % path.name, file=sys.stderr)
        if asset_wanted is not None and asset_wanted != asset_current:
            bad = True
            print("ERROR: %s advertises a stale resource count (%d entries in data/). "
                  "Run: python3 scripts/build_readme.py, then re-render the images (see CONTRIBUTING.md)."
                  % (ASSET_HTML.name, total), file=sys.stderr)
        if bad:
            sys.exit(1)
        print("All READMEs and the banner counts are in sync.")
        return

    for lang, path in OUTPUTS.items():
        path.write_text(rendered[lang], encoding="utf-8")
        print("Wrote %s" % path)
    if asset_wanted is not None and asset_wanted != asset_current:
        ASSET_HTML.write_text(asset_wanted, encoding="utf-8")
        print("Stamped %d entries into %s" % (total, ASSET_HTML))
        print("  -> now re-render the images (see CONTRIBUTING.md 'Social preview & banner')")


if __name__ == "__main__":
    main()
