"""Unit tests for the responsive gate (scripts/check_responsive.py).

The check's value is entirely in which (page, width, view) cases it drives: a breakpoint
nobody probes is a page nobody opened, which is the bug class the whole file exists for.
These tests pin the case list rather than the browser work. License: CC0.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_responsive  # noqa: E402


class WidthTests(unittest.TestCase):
    def test_every_breakpoint_is_probed_with_both_neighbours(self):
        # An off-by-one at a media query is where this bug lives, so 759/760/761 matters
        # more than 760 alone.
        for triple in ((559, 560, 561), (719, 720, 721), (759, 760, 761), (899, 900, 901),
                       (979, 980, 981)):
            for width in triple:
                self.assertIn(width, check_responsive.WIDTHS, triple)

    def test_phone_and_desktop_ends_are_covered(self):
        self.assertIn(320, check_responsive.WIDTHS)
        self.assertIn(1280, check_responsive.WIDTHS)

    def test_widths_are_sorted_and_unique(self):
        self.assertEqual(check_responsive.WIDTHS, sorted(set(check_responsive.WIDTHS)))


class FrameTests(unittest.TestCase):
    def test_each_page_is_measured_at_its_own_width_set(self):
        frames = check_responsive.frames_for([320, 1280])
        for page, views, width_set, _ in check_responsive.PAGES:
            got = sorted(f[0] for f in frames if f[1] == page)
            want = [320, 1280] if width_set == "all" else [320, 768, 1280]
            self.assertEqual(got, want, page)

    def test_cases_expand_every_view(self):
        cases = check_responsive.probe_cases(check_responsive.frames_for([320]))
        index = [c["view"] for c in cases if c["page"] == "index.html"]
        self.assertEqual(sorted(index), ["grid", "table"])
        self.assertEqual(len([c for c in cases if c["page"] == "all.html"]), 1)

    def test_pages_that_do_not_read_the_payload_are_not_expected_to_render_entries(self):
        # A page that renders no entries cannot overflow, so "expect" is what stops this
        # check passing vacuously on a page whose payload never arrived.
        cases = check_responsive.probe_cases(check_responsive.frames_for([320]))
        for page in ("404.html", "changelog.html"):
            self.assertTrue(all(not c["expect"] for c in cases if c["page"] == page), page)
        for page in ("index.html", "all.html"):
            self.assertTrue(all(c["expect"] for c in cases if c["page"] == page), page)


class PageCoverageTests(unittest.TestCase):
    def test_every_html_page_in_site_is_listed(self):
        site = check_responsive.DEFAULT_SITE
        if not site.is_dir():
            self.skipTest("site/ is not built in this checkout")
        listed = {page for page, _, _, _ in check_responsive.PAGES}
        on_disk = {p.name for p in sorted(site.glob("*.html"))}
        self.assertTrue(on_disk <= listed,
                        "unlisted page(s) would never be measured: %s" % sorted(on_disk - listed))

    def test_pages_have_a_known_width_set(self):
        for page, views, width_set, expects in check_responsive.PAGES:
            self.assertIn(width_set, ("all", "static"), page)
            self.assertTrue(views, page)
            self.assertIsInstance(expects, bool, page)


@unittest.skipUnless(shutil.which("node"), "Node is needed for offline probe execution")
class ProbeReuseTests(unittest.TestCase):
    def probe(self, missing_payload=False, missing_controls=False):
        cases = check_responsive.probe_cases(check_responsive.frames_for(check_responsive.WIDTHS))
        script = check_responsive.PROBE_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
        script = script.replace("__CASES__", json.dumps(cases)).replace("__TOLERANCE__", "2")
        script = script.replace("run();", "")
        harness = """
        const pre = {textContent:''};
        const document = {getElementById(){return pre},title:''};
        SCRIPT
        let loads = 0, removals = 0, sleeps = 0, clicks = 0;
        frame = async function(url,width) {
          loads++;
          const hasEntries = (url === '/index.html' || url === '/all.html' || url === '/all.zh-CN.html') && !MISSING_PAYLOAD;
          let view = 'table';
          const win = {innerWidth:width,document:{
            querySelectorAll(selector) {
              if (!hasEntries) return [];
              return ((selector === 'table tr' && view === 'table') ||
                      (selector === '.card' && view === 'grid')) ? [{}] : [];
            },
            getElementById(id) {
              if (MISSING_CONTROLS) return null;
              return {click(){view = id === 'view-grid' ? 'grid' : 'table';clicks++}};
            }
          }};
          return {contentWindow:win,remove(){removals++}};
        };
        sleep = async function(){sleeps++};
        measure = function(win){return {maxX:0,docWidth:win.innerWidth,
                                      clientWidth:win.innerWidth,innerWidth:win.innerWidth}};
        run().then(()=>console.log(JSON.stringify({
          probe:JSON.parse(Buffer.from(pre.textContent,'base64').toString()),
          loads,removals,sleeps,clicks
        }))).catch(e=>{console.error(e);process.exitCode=1});
        """.replace("SCRIPT", script).replace("MISSING_PAYLOAD", json.dumps(missing_payload)) \
            .replace("MISSING_CONTROLS", json.dumps(missing_controls))
        proc = subprocess.run([shutil.which("node"), "-e", harness], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_views_share_one_frame_without_losing_cases_or_controls(self):
        result = self.probe()
        frames = check_responsive.frames_for(check_responsive.WIDTHS)
        cases = check_responsive.probe_cases(frames)
        self.assertEqual(result["loads"], len(frames))
        self.assertEqual(result["probe"]["pageLoads"], len(frames))
        self.assertEqual(result["removals"], len(frames))
        self.assertEqual(len(result["probe"]["results"]), len(cases))
        self.assertEqual(result["clicks"], 2 * len(check_responsive.WIDTHS))
        for row in result["probe"]["results"]:
            if row["page"] == "index.html":
                self.assertTrue(row["viewApplied"])
                self.assertTrue(row["rows"] if row["view"] == "table" else row["cards"])
        self.assertEqual(result["sleeps"], 0, "static pages must not wait for nonexistent entries")

    def test_missing_payload_still_waits_and_is_visible_to_failure_gate(self):
        result = self.probe(missing_payload=True)
        waiting = sum(1 for _, _, _, expects in check_responsive.PAGES if expects)
        self.assertEqual(result["sleeps"], waiting * len(check_responsive.WIDTHS) * 120)
        rows = [r for r in result["probe"]["results"] if r["expect"]]
        self.assertTrue(rows)
        self.assertTrue(all(not (r["rows"] or r["cards"]) for r in rows))

    def test_missing_view_controls_remain_detectable(self):
        result = self.probe(missing_controls=True)
        rows = [r for r in result["probe"]["results"] if r["view"]]
        self.assertTrue(all(not r["viewApplied"] for r in rows))


if __name__ == "__main__":
    unittest.main()
