"""Unit tests for the llms.txt generator (scripts/build_llms.py).

Its whole job is to restate facts that live elsewhere — counts, category totals, the meaning
of each enum — so the failure mode is not a crash but a model quoting a number the README
contradicts. The enum tables are checked against the schema for exactly that reason.
License: CC0.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_llms  # noqa: E402
import build_readme  # noqa: E402

ENTRY = {
    "name": "Nord",
    "url": "https://www.nordtheme.com/",
    "description": "16-colour arctic palette.",
    "license": "MIT",
    "license_family": "permissive",
    "attribution": "not-required",
    "monetization": "allowed",
    "signup": "not-required",
}


class EnumCoverageTests(unittest.TestCase):
    """Every enum value the schema allows must have a plain-English phrase here."""

    def test_attribution_is_covered(self):
        self.assertEqual(set(build_llms.ATTRIBUTION), build_readme.ATTRIBUTION_VALUES)

    def test_monetization_is_covered(self):
        self.assertEqual(set(build_llms.MONETIZATION), build_readme.MONETIZATION_VALUES)

    def test_signup_is_covered(self):
        self.assertEqual(set(build_llms.SIGNUP), build_readme.SIGNUP_VALUES)


class EntryLineTests(unittest.TestCase):
    def test_line_carries_all_four_answers_and_the_url(self):
        line = build_llms.entry_line(ENTRY)
        self.assertIn("**Nord**", line)
        self.assertIn("license: MIT", line)
        self.assertIn("no attribution needed", line)
        self.assertIn("safe in monetized content", line)
        self.assertIn("no account needed", line)
        self.assertTrue(line.endswith(ENTRY["url"]), line)

    def test_a_trailing_full_stop_is_dropped_so_the_line_stays_one_sentence(self):
        self.assertNotIn("palette. |", build_llms.entry_line(ENTRY))

    def test_an_unknown_signup_does_not_render_as_a_python_artifact(self):
        self.assertIn("sign-up unknown", build_llms.entry_line(dict(ENTRY, signup=None)))


class ProvenanceAndConditionsTests(unittest.TestCase):
    def test_both_languages_keep_conditions_and_source(self):
        entry = dict(ENTRY, notes="Advertising requires written permission.",
                     notes_zh="广告用途需书面授权。", license_checked="2026-10-17",
                     license_source="https://example.com/terms")
        line = build_llms.entry_line(entry)
        for value in (entry["notes"], entry["notes_zh"], entry["license_checked"], entry["license_source"]):
            self.assertIn(value, line)
        self.assertTrue(line.endswith(entry["url"]))

    def test_no_date_or_missing_source_never_claims_verification(self):
        for e in (ENTRY, dict(ENTRY, license_checked="2026-10-17")):
            self.assertIn("licence check not recorded", build_llms.entry_line(e))
            self.assertNotIn("licence check recorded:", build_llms.entry_line(e))

    def test_summary_counts_and_instructions_match_records(self):
        cats = [{"category": "Colors", "slug": "colors", "entries": [
            ENTRY, dict(ENTRY, license_checked="2026-10-17", license_source="https://example.com/license")]}]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            build_llms.write_short(cats, out)
            build_llms.write_full(cats, out)
            for name in ("llms.txt", "llms-full.txt"):
                text = (out / name).read_text()
                self.assertIn("1 entries have a recorded licence check date and source; 1 do not", text)
                self.assertNotIn("license-verified", text)
            self.assertIn("Do not omit conditions", (out / "llms-full.txt").read_text())

    def test_every_shipped_note_is_preserved(self):
        for c in build_llms.load_categories():
            for e in c["entries"]:
                line = build_llms.entry_line(e)
                for field in ("notes", "notes_zh"):
                    if e.get(field):
                        self.assertIn(e[field], line, e["name"])

    def test_loads_from_repository_not_invocation_directory(self):
        original = Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.chdir(tmp)
                self.assertEqual(len(build_llms.load_categories()), len(build_readme.CATEGORY_ORDER))
                self.assertIsNotNone(build_llms.linkcheck_status())
        finally:
            os.chdir(original)


class ShippedDataTests(unittest.TestCase):
    def test_categories_are_loaded_in_the_readme_order(self):
        cats = build_llms.load_categories()
        self.assertEqual([c["slug"] for c in cats], build_readme.CATEGORY_ORDER)

    def test_every_shipped_entry_can_be_rendered_as_a_line(self):
        for cat in build_llms.load_categories():
            for entry in cat["entries"]:
                self.assertTrue(build_llms.entry_line(entry).startswith("- **"), entry["name"])


if __name__ == "__main__":
    unittest.main()
