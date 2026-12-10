"""Lock every consumer's constants to the schema fields they are read from.

Both generators read their contract from schema/*.json instead of restating it, and the
display labels in build_readme.py and build_llms.py must cover every enum value. This
test pins those mappings — which schema field feeds which constant — so a renamed field,
a deleted field or a half-added enum value fails CI instead of drifting silently.
Stdlib only. License: CC0.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_llms  # noqa: E402
import build_readme  # noqa: E402
import check_entry  # noqa: E402
import experiences  # noqa: E402

ENTRY = json.loads((ROOT / "schema" / "entry.schema.json").read_text(encoding="utf-8"))
NOTE = json.loads((ROOT / "schema" / "experience.schema.json").read_text(encoding="utf-8"))


def entry_props():
    return ENTRY["definitions"]["entry"]["properties"]


def note_props():
    return NOTE["definitions"]["note"]["properties"]


class EntryContractTests(unittest.TestCase):
    """build_readme.py claims to read the entry contract from the schema; pin that."""

    def test_required_fields_come_from_the_schema(self):
        self.assertEqual(
            tuple(ENTRY["definitions"]["entry"]["required"]),
            build_readme.REQUIRED_ENTRY_FIELDS,
        )

    def test_enums_match_the_schema(self):
        for name, values in (
            ("attribution", build_readme.ATTRIBUTION_VALUES),
            ("monetization", build_readme.MONETIZATION_VALUES),
            ("signup", build_readme.SIGNUP_VALUES),
            ("license_family", build_readme.LICENSE_FAMILY_VALUES),
        ):
            self.assertEqual(set(entry_props()[name]["enum"]), values, name)

    def test_length_limits_match_the_schema(self):
        self.assertEqual(entry_props()["description"]["maxLength"], build_readme.MAX_DESCRIPTION)
        self.assertEqual(entry_props()["description_zh"]["maxLength"], build_readme.MAX_DESCRIPTION_ZH)

    def test_every_enum_value_has_a_display_label(self):
        # A new enum value must gain a label everywhere it is rendered: both README
        # languages, plus the long-form phrases llms.txt carries.
        for name, display in (
            ("attribution", build_readme.ATTR_DISPLAY),
            ("monetization", build_readme.MON_DISPLAY),
            ("signup", build_readme.SIGNUP_DISPLAY),
        ):
            enum = set(entry_props()[name]["enum"])
            for lang in ("en", "zh"):
                self.assertEqual(enum, set(display[lang]), "%s/%s" % (name, lang))

    def test_every_enum_value_has_an_llms_label(self):
        for name, labels in (
            ("attribution", build_llms.ATTRIBUTION),
            ("monetization", build_llms.MONETIZATION),
            ("signup", build_llms.SIGNUP),
        ):
            self.assertEqual(set(entry_props()[name]["enum"]), set(labels), name)


class NoteContractTests(unittest.TestCase):
    """Pin experiences.py's constants to the schema fields they are read from."""

    def test_langs_match(self):
        self.assertEqual(set(experiences.LANGS), set(note_props()["lang"]["enum"]))

    def test_title_bounds_match(self):
        self.assertEqual(experiences.MIN_TITLE, note_props()["title"]["minLength"])
        self.assertEqual(experiences.MAX_TITLE, note_props()["title"]["maxLength"])

    def test_body_bounds_match(self):
        self.assertEqual(experiences.MIN_BODY, note_props()["body"]["minLength"])
        self.assertEqual(experiences.MAX_BODY, note_props()["body"]["maxLength"])

    def test_tag_bounds_match(self):
        tags = note_props()["tags"]
        self.assertEqual(experiences.MAX_TAGS, tags["maxItems"])
        self.assertEqual(experiences.MIN_TAG, tags["items"]["minLength"])
        self.assertEqual(experiences.MAX_TAG, tags["items"]["maxLength"])

    def test_required_and_optional_fields_match(self):
        required = tuple(NOTE["definitions"]["note"]["required"])
        self.assertEqual(required, experiences.REQUIRED_FIELDS)
        optional = set(note_props()) - set(required)
        self.assertEqual(optional, set(experiences.OPTIONAL_FIELDS))

    def test_slug_and_handle_patterns_match(self):
        self.assertEqual(experiences.ID_RE.pattern, note_props()["id"]["pattern"])
        self.assertEqual(experiences.HANDLE_RE.pattern, note_props()["author"]["pattern"])
        self.assertEqual(experiences.HANDLE_RE.pattern, note_props()["reviewed_by"]["pattern"])

    def test_date_pattern_matches(self):
        self.assertEqual(experiences.DATE_RE.pattern, note_props()["date"]["pattern"])

    def test_evidence_pattern_names_the_repo(self):
        # EVIDENCE_RE interpolates experiences.REPO; the schema spells it out. If the
        # repo moves, the schema pattern must move too.
        self.assertIn(experiences.REPO, note_props()["evidence"]["pattern"])


class CrossFieldSchemaTests(unittest.TestCase):
    """The structural cross-field rules live in the schema's allOf; pin the set.

    Six if/then clauses encode the rules check_entry.py and build_readme.py enforce as
    errors: contains_cc0 -> mixed, noncommercial <-> not-allowed (both directions),
    cc0 -> attribution != required, and license_checked <-> license_source (both
    directions). Adding or removing a structural rule must touch all three places
    together, or this test fails.
    """

    def test_six_if_then_clauses(self):
        allof = ENTRY["definitions"]["entry"]["allOf"]
        self.assertEqual(len(allof), 6)
        for clause in allof:
            self.assertIn("if", clause)
            self.assertIn("then", clause)

    def test_every_structural_rule_is_enforced_by_check_entry(self):
        base = {
            "name": "X", "url": "https://example.com/",
            "description": "d", "license": "CC0", "license_family": "cc0",
            "attribution": "not-required", "monetization": "allowed",
        }
        cases = [
            ({"contains_cc0": True, "license_family": "cc0"}, "contains_cc0"),
            ({"license_family": "noncommercial", "monetization": "allowed"}, "noncommercial"),
            ({"monetization": "not-allowed", "license_family": "cc0"}, "not-allowed"),
            ({"license_family": "cc0", "attribution": "required"}, "cc0"),
            ({"license_checked": "2026-01-01"}, "license_source"),
            ({"license_source": "https://example.com/terms"}, "license_checked"),
        ]
        for patch, needle in cases:
            entry = dict(base, **patch)
            errors, warnings = [], []
            check_entry.check_coherence(entry, "w", errors, warnings)
            self.assertTrue(any(needle in e for e in errors), (patch, errors))


if __name__ == "__main__":
    unittest.main()
