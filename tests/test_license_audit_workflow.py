"""Exercise the audit workflow offline: its shell contract and mocked issue API."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/license-audit.yml").read_text()


def block(step, key):
    lines = WORKFLOW[WORKFLOW.index("      - name: " + step):].splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == key + ": |") + 1
    indent = len(lines[start]) - len(lines[start].lstrip())
    body = []
    for line in lines[start:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        body.append(line)
    return textwrap.dedent("\n".join(body))


def report(stale=0, unverified=0, invalid=0):
    return {"total": 5 + unverified + invalid, "checked": 5, "stale_count": stale,
            "unverified_count": unverified, "invalid_count": invalid,
            "stale": [{"entry": "fonts.json/Font", "checked": "2020-01-01", "reason": "old"}
                      for _ in range(stale)],
            "invalid": [{"entry": "fonts.json/Future", "checked": "2999-01-01",
                         "reason": "date is in the future"} for _ in range(invalid)],
            "unverified": [{"risk": 4, "entry": "music.json/Music", "reason": "claims CC0"}
                           for _ in range(unverified)]}


class AuditShellTests(unittest.TestCase):
    def run_audit(self, payload, exit_code):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            (root / "scripts/check_entry.py").write_text(
                "import os,sys\nprint(os.environ['FAKE_REPORT'])\nsys.exit(int(os.environ['FAKE_EXIT']))\n")
            output = root / "output"
            env = dict(os.environ, AUDIT_JSON=str(root / "audit.json"), GITHUB_OUTPUT=str(output),
                       FAKE_REPORT=payload if isinstance(payload, str) else json.dumps(payload),
                       FAKE_EXIT=str(exit_code))
            proc = subprocess.run(["bash", "-c", block("Audit the licence check dates", "run")],
                                  cwd=root, env=env, capture_output=True, text=True)
            return proc, output.read_text() if output.exists() else ""

    def test_real_checker_report_matches_workflow_shell_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "outputs"
            path = root / "audit.json"
            env = dict(os.environ, AUDIT_JSON=str(path), GITHUB_OUTPUT=str(output),
                       PYTHONDONTWRITEBYTECODE="1")
            proc = subprocess.run(["bash", "-c", block("Audit the licence check dates", "run")],
                                  cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(path.read_text())
            self.assertEqual(payload["total"], payload["checked"] + payload["unverified_count"] +
                             payload["invalid_count"])
            self.assertLessEqual(payload["stale_count"], payload["checked"])
            for key in ("stale_count", "unverified_count", "invalid_count"):
                self.assertIn(f"{key}={payload[key]}", output.read_text())

    def test_backlog_is_success_with_counts_available_to_issue_step(self):
        proc, output = self.run_audit(report(unverified=190), 0)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("unverified_count=190", output)
        self.assertIn("stale_count=0", output)

    def test_expected_stale_failure_is_deferred_to_final_gate(self):
        proc, output = self.run_audit(report(stale=2), 1)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("stale_count=2", output)
        self.assertIn("if: steps.audit.outputs.stale_count != '0'", WORKFLOW)

    def test_invalid_input_is_reported_before_the_final_failing_gate(self):
        for payload in (report(invalid=1), report(stale=1, invalid=1)):
            proc, output = self.run_audit(payload, 2)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("invalid_count=1", output)
        self.assertIn("|| steps.audit.outputs.invalid_count != '0'", WORKFLOW)

    def test_crash_and_exit_report_disagreement_fail_closed(self):
        for payload, code in (("not JSON", 2), (report(), 2), (report(stale=1), 0),
                              (report(unverified=1), 1), (report(invalid=1), 0),
                              (report(stale=1, invalid=1), 1)):
            with self.subTest(payload=payload, code=code):
                proc, output = self.run_audit(payload, code)
                self.assertNotEqual(proc.returncode, 0)
                self.assertEqual(output, "")

    def test_counts_cannot_be_negative_or_disagree_with_lists(self):
        for payload in (dict(report(), stale_count=-1), dict(report(), unverified_count=1),
                        dict(report(), checked=True), dict(report(), invalid_count=-1),
                        dict(report(), invalid_count=1)):
            proc, _ = self.run_audit(payload, 0)
            self.assertNotEqual(proc.returncode, 0)

    def test_reconciliation_is_not_conditioned_on_audit_failure(self):
        step = WORKFLOW.split("- name: Reconcile the tracking issue", 1)[1].split("- name:", 1)[0]
        self.assertNotIn("if:", step)
        self.assertNotIn("continue-on-error", WORKFLOW)
        self.assertIn("cancel-in-progress: false", WORKFLOW)


@unittest.skipUnless(shutil.which("node"), "Node is needed for mocked github-script execution")
class IssueReconciliationTests(unittest.TestCase):
    def reconcile(self, payload, issues=()):
        script = block("Reconcile the tracking issue and publish the summary", "script")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit.json"
            path.write_text(json.dumps(payload))
            harness = """
            const calls = [], summaries = [];
            const context = {repo:{owner:'test',repo:'repo'},serverUrl:'https://github.com',runId:123};
            const core = {summary:{addRaw(body){summaries.push(body);return this},async write(){}}};
            const github = {rest:{issues:{
              listForRepo(){},
              async update(params){calls.push({method:'update',...params})},
              async create(params){calls.push({method:'create',...params})},
              async createComment(){throw new Error('Report must replace body, not add comments')}
            }}, async paginate(method, params){calls.push({method:'paginate',...params});return ISSUES}};
            (async()=>{ SCRIPT })().then(()=>console.log(JSON.stringify({calls,summaries}))).catch(e=>{
              console.error(e);process.exitCode=1;
            });
            """.replace("ISSUES", json.dumps(list(issues))).replace("SCRIPT", script)
            proc = subprocess.run([shutil.which("node"), "-e", harness], capture_output=True,
                                  text=True, env=dict(os.environ, AUDIT_JSON=str(path)))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)

    @staticmethod
    def owned(number=1, legacy=False):
        return {"number": number, "user": {"type": "Bot"},
                "title": "🧾 License audit: entries older than a year" if legacy else "tracking",
                "body": "old report" if legacy else "<!-- licence-audit --> old report"}

    def test_backlog_only_creates_issue_and_records_summary(self):
        result = self.reconcile(report(unverified=190))
        created = [c for c in result["calls"] if c["method"] == "create"]
        self.assertEqual(len(created), 1)
        self.assertIn("0 stale; 190 unverified", created[0]["body"])
        self.assertIn("178 more", created[0]["body"])
        self.assertEqual(result["summaries"], [created[0]["body"]])

    def test_invalid_only_creates_an_actionable_issue_and_summary(self):
        result = self.reconcile(report(invalid=1))
        created = next(c for c in result["calls"] if c["method"] == "create")
        self.assertIn("1 invalid", created["body"])
        self.assertIn("Invalid provenance records", created["body"])
        self.assertIn("date is in the future", created["body"])
        self.assertEqual(result["summaries"], [created["body"]])

    def test_stale_or_backlog_replaces_existing_issue_body(self):
        for payload in (report(stale=1), report(unverified=1), report(invalid=1)):
            result = self.reconcile(payload, [self.owned()])
            updates = [c for c in result["calls"] if c["method"] == "update"]
            self.assertEqual(len(updates), 1)
            self.assertIn("<!-- licence-audit -->", updates[0]["body"])
            self.assertNotIn("state", updates[0])

    def test_empty_queue_closes_owned_issue_with_current_report(self):
        result = self.reconcile(report(), [self.owned()])
        update = next(c for c in result["calls"] if c["method"] == "update")
        self.assertEqual(update["state"], "closed")
        self.assertEqual(update["state_reason"], "completed")
        self.assertIn("0 stale; 0 unverified", update["body"])

    def test_clean_run_without_owned_issue_does_not_create_one(self):
        result = self.reconcile(report())
        self.assertEqual([c["method"] for c in result["calls"]], ["paginate"])
        self.assertEqual(len(result["summaries"]), 1)

    def test_legacy_bot_issue_migrates_and_duplicates_are_closed(self):
        result = self.reconcile(report(unverified=1), [self.owned(1, legacy=True), self.owned(2)])
        updates = [c for c in result["calls"] if c["method"] == "update"]
        self.assertEqual(updates[0]["issue_number"], 1)
        self.assertIn("backlog", updates[0]["title"])
        self.assertEqual(updates[1]["state"], "closed")

    def test_manual_issue_with_same_label_or_marker_is_not_overwritten(self):
        human = dict(self.owned(), user={"type": "User"})
        result = self.reconcile(report(unverified=1), [human])
        self.assertEqual([c["method"] for c in result["calls"]], ["paginate", "create"])
