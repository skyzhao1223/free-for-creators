#!/usr/bin/env python3
"""Report how much of the directory is translated into a target language.

The directory's source of truth is English; `description_zh` / `notes_zh` are the
pioneer translation. Adding another language means adding `description_<suffix>` /
`notes_<suffix>` fields to the same entries — never a second copy of the list.

This script is the "translation board": it lists which entries still need a
`description_<suffix>` (and a `notes_<suffix>` when the entry has English notes), so a
contributor can claim a handful and send a small PR. It is deliberately a *report*,
not a gate: a language is only enforced (via `--strict-zh`'s future siblings) once it
reaches full coverage, so the list can start empty-in-spirit and grow without blocking
anybody.

Stdlib only. License: CC0.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_readme import load_categories  # noqa: E402

# BCP 47 language tag -> data-field suffix. The `_zh` suffix predates this table; the
# others follow `_` + tag lowercased with `-` folded to `_` (`zh-TW` -> `_zh_tw`).
LANG_SUFFIX = {
    "zh": "_zh",
    "zh-TW": "_zh_tw",
    "ja": "_ja",
    "ko": "_ko",
}

DEFAULT_LANG = "zh-TW"
DEFAULT_LIMIT = 60


def suffix_for(lang):
    key = lang.strip()
    if key not in LANG_SUFFIX:
        raise SystemExit("unknown --lang %r (supported: %s)"
                         % (key, ", ".join(sorted(LANG_SUFFIX))))
    return LANG_SUFFIX[key]


def scan(categories, suffix):
    """Return per-entry gaps plus aggregate counts.

    Each record: dict(category, name, url, missing_desc, missing_notes). An entry is
    only ever "missing notes" when the English original actually has notes.
    """
    rows = []
    for cat in categories:
        for e in cat["entries"]:
            missing_desc = not e.get("description" + suffix)
            missing_notes = bool(e.get("notes")) and not e.get("notes" + suffix)
            if missing_desc or missing_notes:
                rows.append({
                    "category": cat["category"],
                    "name": e["name"],
                    "url": e["url"],
                    "missing_desc": missing_desc,
                    "missing_notes": missing_notes,
                })
    total = sum(len(c["entries"]) for c in categories)
    with_notes = sum(1 for c in categories for e in c["entries"] if e.get("notes"))
    translated_desc = total - sum(1 for r in rows if r["missing_desc"])
    translated_notes = with_notes - sum(1 for r in rows if r["missing_notes"])
    return rows, {
        "total": total,
        "with_notes": with_notes,
        "translated_desc": translated_desc,
        "translated_notes": translated_notes,
        "missing_desc": total - translated_desc,
        "missing_notes": with_notes - translated_notes,
    }


def render(rows, counts, categories, suffix, lang, limit):
    out = []
    out.append("%s: %d/%d descriptions translated, %d/%d notes translated."
               % (lang, counts["translated_desc"], counts["total"],
                  counts["translated_notes"], counts["with_notes"]))
    out.append("")
    out.append("## By category")
    out.append("| Category | Entries | Missing description | Missing notes |")
    out.append("| --- | --- | --- | --- |")
    by_cat = {}
    for c in categories:
        by_cat[c["category"]] = c["entries"]
    # Reuse the rows already collected but keep category order stable via the callers' list.
    per = {}
    for r in rows:
        d = per.setdefault(r["category"], {"desc": 0, "notes": 0, "total": 0})
        d["desc"] += 1 if r["missing_desc"] else 0
        d["notes"] += 1 if r["missing_notes"] else 0
    for name, entries in by_cat.items():
        d = per.get(name, {"desc": 0, "notes": 0, "total": 0})
        d["total"] = len(entries)
        out.append("| %s | %d | %d | %d |" % (name, len(entries), d["desc"], d["notes"]))
    out.append("")
    if not rows:
        out.append("Every entry is translated into %s." % lang)
        return "\n".join(out) + "\n"
    shown = rows[:limit]
    out.append("## Needs %s (first %d of %d)" % (suffix, len(shown), len(rows)))
    for r in shown:
        tag = []
        if r["missing_desc"]:
            tag.append("description")
        if r["missing_notes"]:
            tag.append("notes")
        out.append("- [%s](%s) — %s — missing %s"
                   % (r["name"], r["url"], r["category"], " + ".join(tag)))
    if len(rows) > limit:
        out.append("… and %d more." % (len(rows) - limit))
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", default=DEFAULT_LANG, help="target language tag (default: %(default)s)")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                    help="cap the per-entry list (default: %(default)s)")
    ap.add_argument("--fail", action="store_true",
                    help="exit 1 when anything is untranslated (a future gate, not CI)")
    args = ap.parse_args()

    suffix = suffix_for(args.lang)
    categories = load_categories()
    rows, counts = scan(categories, suffix)
    sys.stdout.write(render(rows, counts, categories, suffix, args.lang, args.limit))
    if args.fail and rows:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
