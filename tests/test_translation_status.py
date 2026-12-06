"""Unit tests for the translation board (scripts/translation_status.py).

The board decides what counts as "needs translating", and that logic is exactly the
kind that regresses silently: a field-name typo, or notes being ignored, would turn
the weekly issue into noise without failing any build. Stdlib only. License: CC0.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import translation_status  # noqa: E402


def entry(name, url, description, **extra):
    e = {"name": name, "url": url, "description": description}
    e.update(extra)
    return e


class SuffixTests(unittest.TestCase):
    def test_suffix_maps_known_languages(self):
        self.assertEqual(translation_status.suffix_for("zh"), "_zh")
        self.assertEqual(translation_status.suffix_for("zh-TW"), "_zh_tw")
        self.assertEqual(translation_status.suffix_for("ja"), "_ja")

    def test_unknown_language_raises(self):
        with self.assertRaises(SystemExit):
            translation_status.suffix_for("fr")


class ScanTests(unittest.TestCase):
    def test_an_untouched_directory_is_all_missing(self):
        cats = [{"category": "Music", "entries": [
            entry("A", "https://a/", "desc", notes="note"),
            entry("B", "https://b/", "desc"),
        ]}]
        rows, counts = translation_status.scan(cats, "_zh_tw")
        self.assertEqual(counts["total"], 2)
        self.assertEqual(counts["translated_desc"], 0)
        self.assertEqual(counts["missing_desc"], 2)
        # Only the entry that actually has English notes is "missing notes".
        self.assertEqual(counts["missing_notes"], 1)

    def test_translated_fields_clear_the_backlog(self):
        cats = [{"category": "Music", "entries": [
            entry("A", "https://a/", "desc", notes="note",
                  description_zh_tw="描述", notes_zh_tw="備註"),
        ]}]
        rows, counts = translation_status.scan(cats, "_zh_tw")
        self.assertEqual(rows, [])
        self.assertEqual(counts["translated_desc"], 1)
        self.assertEqual(counts["translated_notes"], 1)

    def test_notes_are_only_required_when_present(self):
        cats = [{"category": "Music", "entries": [
            entry("A", "https://a/", "desc", description_zh_tw="描述"),
        ]}]
        rows, counts = translation_status.scan(cats, "_zh_tw")
        # No English notes, so no notes gap — the entry is fully translated.
        self.assertEqual(rows, [])
        self.assertEqual(counts["missing_notes"], 0)


class RenderTests(unittest.TestCase):
    def test_report_lists_gaps_and_a_tail_count(self):
        cats = [{"category": "Music", "entries": [
            entry("A", "https://a/", "desc", notes="note"),
        ]}]
        rows, counts = translation_status.scan(cats, "_zh_tw")
        text = translation_status.render(rows, counts, cats, "_zh_tw", "zh-TW", 60)
        self.assertIn("0/1 descriptions", text)
        self.assertIn("[A](https://a/)", text)
        self.assertIn("missing description + notes", text)

    def test_full_coverage_says_so(self):
        cats = [{"category": "Music", "entries": [
            entry("A", "https://a/", "desc", description_zh_tw="描述"),
        ]}]
        rows, counts = translation_status.scan(cats, "_zh_tw")
        text = translation_status.render(rows, counts, cats, "_zh_tw", "zh-TW", 60)
        self.assertIn("Every entry is translated into zh-TW.", text)


if __name__ == "__main__":
    unittest.main()
