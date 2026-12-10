"""Unit tests for the site generator (scripts/build_site.py) and its two history outputs.

The feed and the changelog are the only artifacts here derived from git history rather than
from data/, which makes them the easiest to get subtly wrong: an unescaped ampersand in a
category name, a commit that touched data/ but changed no entry, a new category whose
entries never appear because the file itself was the only thing the diff saw. Stdlib only.
License: CC0.
"""
import json
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_site  # noqa: E402

COMMITS = [
    {"sha": "a" * 40, "date": "2026-10-18", "subject": "data: add two entries",
     "changes": [
         {"kind": "added", "file": "colors.json", "entry": {"name": "Nord", "url": "https://x/"},
          "category": "Colors & Gradients"},
         {"kind": "corrected", "file": "fonts.json",
          "entry": {"name": "Lexend", "url": "https://y/"}, "category": "Fonts"},
     ]},
    {"sha": "b" * 40, "date": "2026-10-11", "subject": "data: remove one",
     "changes": [{"kind": "removed", "file": "music.json",
                  "entry": {"name": "Gone", "url": "https://z/"}, "category": "Music"}]},
]


class EscapingTests(unittest.TestCase):
    def test_esc_covers_the_four_characters_that_break_markup(self):
        self.assertEqual(build_site.esc('a & b < c > d "e"'), "a &amp; b &lt; c &gt; d &quot;e&quot;")


class CatColorTests(unittest.TestCase):
    INDEX = '<script>const CAT_COLORS = { "music": "#111", "fonts": "#222" };'

    def test_accepts_full_coverage(self):
        self.assertEqual(build_site.check_cat_colors(self.INDEX, ["music", "fonts"]), [])

    def test_reports_a_missing_slug(self):
        problems = build_site.check_cat_colors(self.INDEX, ["music", "fonts", "colors"])
        self.assertTrue(any("colors" in p for p in problems), problems)

    def test_reports_a_slug_that_no_longer_exists(self):
        problems = build_site.check_cat_colors(self.INDEX, ["music"])
        self.assertTrue(any("not in CATEGORY_ORDER" in p for p in problems), problems)

    def test_reports_an_unparseable_map(self):
        problems = build_site.check_cat_colors("<script>const NOPE = {};</script>", ["music"])
        self.assertEqual(len(problems), 1)


class SitemapTests(unittest.TestCase):
    def test_lists_every_page_and_the_feed(self):
        xml = build_site.render_sitemap("2026-10-18")
        for url in ("", "all.html", "all.zh-CN.html", "changelog.html", "feed.xml"):
            self.assertIn("%s%s<" % (build_site.PAGES_URL, url), xml.replace("</loc>", "<"))
        self.assertEqual(xml.count("<lastmod>2026-10-18</lastmod>"), 5)


class StaticMirrorI18nTests(unittest.TestCase):
    CATEGORIES = [{
        "slug": "music", "category": "Music", "category_zh": "音乐",
        "description": "English category", "description_zh": "中文分类",
        "entries": [{
            "name": "Example", "url": "https://example.net/", "description": "English entry",
            "description_zh": "中文条目", "license": "CC0", "license_family": "cc0",
            "attribution": "not-required", "monetization": "allowed", "signup": "not-required",
            "notes": "English note", "notes_zh": "中文备注",
        }],
    }]

    def test_zh_mirror_renders_chinese_fields(self):
        html = build_site.render_all_html(self.CATEGORIES, 1, "2026-10-18", lang="zh")
        self.assertIn('<html lang="zh-CN">', html)
        for text in ("音乐", "中文分类", "中文条目", "中文备注", "English version (no JS)"):
            self.assertIn(text, html)
        self.assertIn('hreflang="zh-CN"', html)
        self.assertNotIn("English category", html)

    def test_en_mirror_stays_english(self):
        html = build_site.render_all_html(self.CATEGORIES, 1, "2026-10-18")
        self.assertIn('<html lang="en">', html)
        self.assertIn("English entry", html)
        self.assertNotIn("中文条目", html)


class ChangelogSentenceTests(unittest.TestCase):
    def test_sentences_name_the_resource_and_the_category(self):
        self.assertEqual(
            build_site.change_sentence(COMMITS[0]["changes"][0]),
            "Added Nord to Colors & Gradients")

    def test_corrected_and_removed_read_differently(self):
        self.assertTrue(build_site.change_sentence(COMMITS[0]["changes"][1]).startswith("Corrected"))
        self.assertTrue(build_site.change_sentence(COMMITS[1]["changes"][0]).startswith("Removed"))

    def test_a_category_only_change_says_so(self):
        change = {"kind": "category-added", "file": "colors.json", "entry": None,
                  "category": "Colors & Gradients"}
        self.assertEqual(build_site.change_sentence(change), "Added the Colors & Gradients category")

    def test_title_is_a_sentence_for_one_change_and_a_summary_for_many(self):
        self.assertEqual(build_site.feed_entry_title(COMMITS[0]["changes"][:1]),
                         "Added Nord to Colors & Gradients")
        self.assertEqual(build_site.feed_entry_title(COMMITS[0]["changes"]),
                         "2 entry changes in Colors & Gradients, Fonts")


class FeedTests(unittest.TestCase):
    def test_feed_is_well_formed_and_escapes_ampersands(self):
        xml = build_site.render_feed(COMMITS, "2026-10-18")
        root = ET.fromstring(xml)
        ns = "{http://www.w3.org/2005/Atom}"
        self.assertEqual(root.tag, ns + "feed")
        titles = [e.find(ns + "title").text for e in root.findall(ns + "entry")]
        self.assertEqual(titles[0], "2 entry changes in Colors & Gradients, Fonts")
        # Escaped on the wire, and parsed back to a single ampersand — not "&amp;amp;".
        self.assertIn("Colors &amp; Gradients", xml)
        self.assertIn("Colors & Gradients", titles[0])

    def test_feed_links_each_commit(self):
        xml = build_site.render_feed(COMMITS, "2026-10-18")
        self.assertIn("https://github.com/%s/commit/%s" % (build_site.REPO, "a" * 40), xml)

    def test_updated_comes_from_the_newest_commit_not_the_clock(self):
        xml = build_site.render_feed(COMMITS, "2020-01-01")
        root = ET.fromstring(xml)
        ns = "{http://www.w3.org/2005/Atom}"
        self.assertEqual(root.find(ns + "updated").text, "2026-10-18T00:00:00Z")

    def test_feed_caps_its_entries(self):
        many = [dict(COMMITS[0], sha="%040d" % i) for i in range(build_site.FEED_ENTRIES + 20)]
        root = ET.fromstring(build_site.render_feed(many, "2026-10-18"))
        ns = "{http://www.w3.org/2005/Atom}"
        self.assertEqual(len(root.findall(ns + "entry")), build_site.FEED_ENTRIES)

    def test_an_empty_history_still_produces_a_valid_feed(self):
        root = ET.fromstring(build_site.render_feed([], "2026-10-18"))
        ns = "{http://www.w3.org/2005/Atom}"
        self.assertEqual(root.findall(ns + "entry"), [])


class ChangelogPageTests(unittest.TestCase):
    def test_page_lists_every_change_and_is_escaped(self):
        html = build_site.render_changelog(COMMITS, 214, "2026-10-18")
        self.assertIn("What&#39;s new", html)
        self.assertIn("Added Nord to Colors &amp; Gradients", html)
        self.assertIn("2026-10-11", html)
        self.assertIn("do not edit by hand", html)
        self.assertIn('class="changes"', html)

    def test_empty_history_explains_itself_rather_than_rendering_blank(self):
        html = build_site.render_changelog([], 214, "2026-10-18")
        self.assertIn("shallow clone", html)


class ShippedDataIntegrationTests(unittest.TestCase):
    def test_payloads_cover_every_slug_and_a_total_that_matches(self):
        cats = build_site.load_categories()
        payload = build_site.payloads(cats)
        for slug in build_site.CATEGORY_ORDER:
            self.assertIn("%s.json" % slug, payload)
        all_json = json.loads(payload["all.json"])
        entries = sum(len(c["entries"]) for c in cats)
        self.assertEqual(all_json["total"], entries)
        self.assertEqual([c["slug"] for c in all_json["categories"]],
                         list(build_site.CATEGORY_ORDER))

    def test_jsonld_carries_the_real_total(self):
        cats = build_site.load_categories()
        total = sum(len(c["entries"]) for c in cats)
        ld = build_site.jsonld(cats, total, "2026-10-18")
        self.assertEqual(ld["@graph"][0]["numberOfItems"], total)

    def test_history_is_newest_first_and_every_change_knows_its_category(self):
        commits = build_site.data_history(limit=25)
        self.assertTrue(commits, "the repository should have data/ history")
        dates = [c["date"] for c in commits]
        self.assertEqual(dates, sorted(dates, reverse=True))
        for commit in commits:
            self.assertTrue(commit["changes"], "a commit with no entry change is filtered out")
            for change in commit["changes"]:
                self.assertTrue(change.get("category"), change)
                self.assertIn(change["kind"], {"added", "corrected", "removed"})

    def test_social_preview_png_size_is_read_from_the_file(self):
        self.assertEqual(build_site.png_size(build_site.SOCIAL_PNG_SRC), (1280, 640))


class BatchedHistoryTests(unittest.TestCase):
    def test_real_history_uses_at_most_three_git_processes(self):
        original = subprocess.run
        calls = []
        def tracked(*args, **kwargs):
            calls.append(args[0])
            return original(*args, **kwargs)
        with patch.object(subprocess, "run", tracked):
            commits = build_site.data_history(limit=25)
        self.assertTrue(commits)
        self.assertLessEqual(len(calls), 3, calls)
        self.assertEqual(sum(c[1] == "cat-file" for c in calls), 2)

    def test_snapshots_match_the_original_category_reader(self):
        import check_pr
        refs = build_site.git("log", "-2", "--format=%H", "--", "data/").stdout.splitlines()
        refs = [ref for sha in refs for ref in (sha, sha + "^")]
        got = build_site.category_trees(refs)
        for ref in refs:
            self.assertEqual(got[ref], check_pr.categories_at(ref))

    def test_batch_decode_respects_binary_lengths_and_missing_objects(self):
        blob = b'{"multiline":\n "value"}\n'
        raw = b"a" * 40 + b" blob " + str(len(blob)).encode() + b"\n" + blob + b"\n"
        raw += b"missing:data missing\n"
        result = subprocess.CompletedProcess([], 0, stdout=raw, stderr=b"")
        with patch.object(subprocess, "run", return_value=result) as run:
            objects = build_site.git_objects(["a" * 40, "missing:data", "a" * 40])
        self.assertEqual(objects["a" * 40], ("blob", blob, 20))
        self.assertIsNone(objects["missing:data"])
        self.assertEqual(run.call_args.kwargs["input"].count(b"\n"), 2)

    def test_truncated_batch_output_is_rejected(self):
        result = subprocess.CompletedProcess([], 0, stdout=b"a blob 100\nshort\n", stderr=b"")
        with patch.object(subprocess, "run", return_value=result):
            with self.assertRaises(ValueError):
                build_site.git_objects(["a"])

    def test_temp_history_preserves_add_correct_remove_and_ignores_field_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, check=True,
                                      capture_output=True, text=True).stdout.strip()
            git("init", "-q")
            git("config", "user.name", "test")
            git("config", "user.email", "test@example.com")
            git("config", "commit.gpgsign", "false")
            (root / "initial").write_text("root has no data")
            git("add", ".")
            git("commit", "-qm", "root")
            data = root / "data"
            data.mkdir()
            doc = {"category": "Fonts", "entries": [{"name": "A", "url": "https://a/"}]}
            (data / "fonts.json").write_text(json.dumps(doc))
            git("add", ".")
            git("commit", "-qm", "add category")
            doc["entries"][0]["notes"] = "Credit required"
            (data / "fonts.json").write_text(json.dumps(doc))
            git("add", ".")
            git("commit", "-qm", "correct licence")
            (data / "experiences").mkdir()
            (data / "experiences/notes.json").write_text('{"notes":[]}')
            git("add", ".")
            git("commit", "-qm", "field notes only")
            (data / "fonts.json").unlink()
            git("add", "-u")
            git("commit", "-qm", "remove category")
            with patch.object(build_site, "ROOT", root):
                commits = build_site.data_history()
            self.assertEqual([c["subject"] for c in commits],
                             ["remove category", "correct licence", "add category"])
            self.assertEqual([c["changes"][0]["kind"] for c in commits],
                             ["removed", "corrected", "added"])
            self.assertTrue(all(c["changes"][0]["category"] == "Fonts" for c in commits))


class LicenceProvenanceTests(unittest.TestCase):
    def test_missing_or_partial_record_is_not_described_as_verified(self):
        for entry in ({}, {"license_checked": "2026-01-01"},
                      {"license_source": "https://example.com/license"}):
            html = build_site.licence_provenance(entry)
            self.assertIn("No licence verification record", html)
            self.assertNotIn("<time", html)

    def test_record_displays_the_actual_date_and_escaped_source(self):
        html = build_site.licence_provenance({"license_checked": "2026-01-01",
                                             "license_source": 'https://example.com/?x=1&y="2"'})
        self.assertIn('<time datetime="2026-01-01">2026-01-01</time>', html)
        self.assertIn('href="https://example.com/?x=1&amp;y=&quot;2&quot;"', html)
        self.assertIn("Licence check recorded", html)

    def test_static_page_and_jsonld_do_not_claim_blanket_verification(self):
        cats = build_site.load_categories()
        total = sum(len(c["entries"]) for c in cats)
        html = build_site.render_all_html(cats, total, "2026-01-01")
        entries = [e for c in cats for e in c["entries"]]
        recorded = sum(bool(e.get("license_checked") and e.get("license_source")) for e in entries)
        self.assertEqual(html.count("Licence check recorded:"), recorded)
        self.assertEqual(html.count("No licence verification record"), total - recorded)
        self.assertNotIn("license-verified", html.lower())
        self.assertNotIn("license-verified", json.dumps(build_site.jsonld(cats, total, "2026-01-01")).lower())
        self.assertNotIn("license-verified", build_site.render_feed(COMMITS, "2026-01-01").lower())


if __name__ == "__main__":
    unittest.main()
