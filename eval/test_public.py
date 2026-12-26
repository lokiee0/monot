#!/usr/bin/env python3
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import unittest.mock

import harness
import public
import test_harness

BINARY = harness.BINARY
CWD = public.HOME + "/code/app"
FACT = "---\nname: %s\ndescription: %s\nmetadata:\n  type: %s\nsource: %s\n---\n\n%s\n"


def user(ts, text, branch, pid):
    return dict(type="user", timestamp=ts, cwd=CWD, gitBranch=branch, entrypoint="cli", promptId=pid,
                message=dict(role="user", content=text))


def said(ts, text, branch, mid):
    return dict(type="assistant", timestamp=ts, gitBranch=branch,
                message=dict(id=mid, role="assistant", content=[dict(type="text", text=text)]))


def read(ts, path, branch, mid):
    return [dict(type="assistant", timestamp=ts, gitBranch=branch, message=dict(id=mid, role="assistant", content=[
                dict(type="tool_use", id="tool-" + mid, name="Read", input=dict(file_path=path))])),
            dict(type="user", timestamp=ts, cwd=CWD, gitBranch=branch, message=dict(role="user", content=[
                dict(type="tool_result", tool_use_id="tool-" + mid, content="ok")]))]


ONE = [
    user("2026-01-05T10:00:00Z", "Build ABC-12 so exports stop failing on empty rows", "feat-a", "p1"),
    *read("2026-01-05T10:00:30Z", CWD + "/src/export.py", "feat-a", "m0"),
    said("2026-01-05T10:01:00Z", "Plan: edit src/export.py first.", "feat-a", "m1"),
    user("2026-01-05T10:10:00Z", "run the tests and open the PR please", "feat-a", "p2"),
    said("2026-01-05T10:11:00Z", "Opened PR #345 at commit abc1234def; touched %s/src/export.py. Next: ABC-12 review." % CWD,
         "feat-a", "m2"),
]
TWO = [
    user("2026-01-07T09:00:00Z", "keep going on the export fix for ABC-12", "feat-a", "p1"),
    said("2026-01-07T09:01:00Z", "Going.", "feat-a", "m3"),
    user("2026-01-07T09:10:00Z", "<task-notification><task-id>t1</task-id></task-notification>", "feat-a", "p2"),
    said("2026-01-07T09:11:00Z", "Noted.", "feat-a", "m4"),
]
OTHER = [
    user("2026-01-08T09:00:00Z", "rename the billing page title to Invoices", "main", "p1"),
    said("2026-01-08T09:01:00Z", "Renamed.", "main", "m5"),
]
MEMORIES = {
    "app/export-null-rows": ("gotcha", "old 2026-01-02T03:04:05Z", "ABC-12: exports fail on empty rows",
                             "The null check in src/export.py must run before the batch seals."),
    "app/export-review-state": ("state", "one 2026-01-06T00:00:00Z", "ABC-12 waits for review",
                                "PR #345 for ABC-12 waits for a review of the empty-row test."),
    "app/export-old-home": ("pointer", "old 2026-01-02T03:04:05Z", "ABC-12 was first seen in src/gone.py",
                            "The export of ABC-12 lived in src/gone.py before it moved."),
    "builtin/app/export-owner": ("project", "", "ABC-12 belongs to the export team", "The export team owns ABC-12."),
    "global/small-prs": ("preference", "old 2026-01-01T00:00:00Z", "Keep each pull request small",
                         "Keep each pull request under 300 changed lines."),
}
LABELS = {
    "one": dict(prompts=dict(p1=dict(useful=["app/export-null-rows", "builtin/app/export-owner"],
                                     near_miss=["app/export-old-home"]),
                             p2=dict(useful=["app/export-null-rows"]))),
    "two": dict(prompts=dict(p1=dict(useful=["app/export-review-state"])),
                handoff=dict(earlier="one", receives=dict(tickets=["ABC-12"], prs=["345"], commits=["abc1234"],
                                                          paths=["src/export.py", "src/never-named.py"]))),
    "other": dict(prompts=dict(p1=dict(useful=[])), handoff=dict(earlier="one", receives={})),
}


def tiny_set():
    """A made-up set in the layout of eval/public/: one repo, five memories and ten fillers that open the gate."""
    root = tempfile.mkdtemp()
    bank = ["deploy", "standup", "linter", "wildcard", "staging", "billing", "release", "browser", "runner", "rota", "cache"]
    fillers = {"app/filler-%d" % i: ("decision", "old 2026-01-01T00:00:00Z", "The %s runs before the %s" % (a, b),
                                     "The %s step runs before the %s step." % (a, b))
               for i, (a, b) in enumerate(zip(bank, bank[1:]))}
    for address, (kind, source, description, body) in {**MEMORIES, **fillers}.items():
        path = os.path.join(root, "memories", address + ".md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(FACT % (address.rsplit("/", 1)[1], description, kind, source, body))
    os.makedirs(os.path.join(root, "trees", "app", "src"))
    open(os.path.join(root, "trees", "app", "src", "export.py"), "w").close()
    os.makedirs(os.path.join(root, "sessions", "app"))
    for sid, lines in (("one", ONE), ("two", TWO), ("other", OTHER)):
        with open(os.path.join(root, "sessions", "app", sid + ".jsonl"), "w") as fh:
            fh.writelines(json.dumps(o) + "\n" for o in lines)
        with open(os.path.join(root, "sessions", "app", sid + ".labels.json"), "w") as fh:
            json.dump(LABELS[sid], fh)
    return root


def words(text):
    return set(re.findall(r"[a-z]{4,}", text.lower()))


def identifiers(text):
    """The ticket IDs, PR numbers, commit hashes, paths and backticked symbols of `text`, by the patterns of harness.py."""
    patterns = (harness.TICKET, harness.LOWER, harness.PR, harness.GH_PR, harness.PR_URL, harness.COMMIT, harness.PATH,
                harness.IDENT)
    return {m.group(1 if p.groups else 0).strip("`").rstrip(".,;:") for p in patterns for m in p.finditer(text)}


def silent(sessions):
    """A replay in which nothing reached any session."""
    return dict(got={(s["sid"], i): dict(gate=[], pick=[]) for s in sessions for i in range(len(s["turns"]))},
                habits={}, pushes={}, pushed=set(), timings=[], errors=[], jobs=None)


class PublicSetTest(unittest.TestCase):
    def test_the_set_holds_the_minimums_and_every_label_fits(self):
        memories, sessions = public.load()
        by_sid = {s["sid"]: s for s in sessions}
        m = public.measure(sessions, silent(sessions))
        self.assertGreaterEqual(len({s["repo"] for s in sessions}), 3)
        for key, least in (("prompts", 40), ("nothing", 12), ("near_miss_prompts", 10), ("pairs", 8), ("other_task", 2)):
            self.assertGreaterEqual(m[key], least, key)
        for s in sessions:
            self.assertTrue(s["cwd"].startswith(public.HOME + "/"), s["sid"])
            self.assertEqual(sorted(s["labels"]["prompts"]), sorted(t["prompt_id"] for t in s["real"]), s["sid"])
            for t in s["real"]:
                label = s["labels"]["prompts"][t["prompt_id"]]
                near = label.get("near_miss", [])
                self.assertFalse(set(near) & set(label["useful"]), s["sid"])
                self.assertTrue({public.scope_of(a) for a in label["useful"]} <= {None, s["repo"]}, s["sid"])
                for a in near:
                    self.assertEqual(public.scope_of(a), s["repo"], "a near-miss memory is in the prompt's repo")
                    self.assertTrue(words(t["ask"]) & words(harness.memory_text(memories[a])), "%s shares no word with %s" % (a, t["ask"]))
            pair = s["labels"].get("handoff")
            if pair:
                earlier = by_sid[pair["earlier"]]
                self.assertEqual(earlier["repo"], s["repo"], s["sid"])
                self.assertLess(earlier["last"], s["first"], s["sid"])
                self.assertTrue(set(pair["receives"]) <= set(harness.CLASSES), s["sid"])
        for address, path in memories.items():
            self.assertTrue(harness.front(path, "description"), address)
            kinds = ("user", "feedback", "project", "reference") if address.startswith("builtin/") else \
                ("decision", "preference", "pointer", "state", "gotcha")
            self.assertIn(harness.front(path, "type"), kinds, address)

    def test_nothing_in_the_set_names_a_real_home(self):
        for folder, _, names in os.walk(public.SET):
            for name in names:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    text = fh.read()
                self.assertNotIn(harness.HOME, text, name)
                self.assertNotIn("/Users/", text, name)

    def test_the_crowd_is_180_memories_a_repo_that_share_no_identifier_with_the_set(self):
        memories, sessions = public.load()
        theirs = set()
        for path in list(memories.values()) + [s["path"] for s in sessions]:
            with open(path, encoding="utf-8") as fh:
                theirs |= identifiers(fh.read().replace("\\n", "\n"))
        self.assertTrue({"TID-142", "212", "4be91c7", "src/tidepool/retry.py", "RateFor"} <= theirs)
        taken = {a.rsplit("/", 1)[1] for a in memories}
        for repo in sorted({s["repo"] for s in sessions}):
            with open(os.path.join(public.SET, "crowd", repo + ".json"), encoding="utf-8") as fh:
                crowd = json.load(fh)
            names = [m["name"] for m in crowd]
            self.assertEqual((len(crowd), len(set(names))), (public.CROWD_MAX, public.CROWD_MAX), repo)
            self.assertFalse(set(names) & taken, repo)
            for m in crowd:
                self.assertEqual(sorted(m), ["body", "description", "name", "type"], m.get("name"))
                self.assertRegex(m["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertIn(m["type"], ("decision", "gotcha"), m["name"])
                self.assertLessEqual(len(m["description"]), 200, m["name"])
                # test_nothing_in_the_set_names_a_real_home covers this machine's home; these are anybody's.
                text = "\n".join((m["name"], m["description"], m["body"]))
                self.assertNotRegex(text, r"/Users/|/home/")
                for found in identifiers(text):
                    self.assertFalse([x for x in theirs if x == found or ("/" in found and x.endswith("/" + found))],
                                     "%s shares %s with the set" % (m["name"], found))

    def test_measure_counts_each_number(self):
        root = tiny_set()
        self.addCleanup(shutil.rmtree, root)
        memories, sessions = public.load(root)
        self.assertEqual([s["sid"] for s in sessions], ["one", "two", "other"])
        self.assertEqual(len(memories), 15)
        r = silent(sessions)
        r["got"]["one", 0] = dict(gate=["app/export-null-rows", "app/export-old-home"], pick=["app/filler-1"])
        r["got"]["other", 0] = dict(gate=["app/filler-2"], pick=["app/filler-3"])
        r["habits"] = dict(one=["global/small-prs"], two=["app/export-review-state"])
        record = dict(prompt=2, text="## Identifiers\ntickets: ABC-12\nprs: #345\ncommits: abc1234def\npaths: src/export.py\n")
        late = dict(prompt=4, text="paths: src/never-named.py\n")
        r.update(pushes=dict(two=[record, late]), pushed={"two", "other"}, timings=[5.0, 7.0, 9.0, 30.0])
        m = public.measure(sessions, r)
        self.assertEqual((m["gate", "useful"], m["gate", "injections"], m["pick", "useful"], m["pick", "injections"]), (1, 3, 0, 2))
        self.assertEqual((m["gate", "false"], m["pick", "false"], m["false_cases"], m["nothing"]), (1, 1, 1, 1),
                         "each memory that reaches a case with no useful memory")
        self.assertEqual((m["gate", "near_miss"], m["pick", "near_miss"], m["near_misses"], m["near_miss_prompts"]), (1, 0, 1, 1))
        self.assertEqual((m["not_delivered"], m["useful"]), (1, 4),
                         "the gate on an earlier case and the habit list deliver; only export-owner reaches no session")
        self.assertEqual(m["habit_lines"], 2)
        self.assertEqual((m["carried"], m["identifiers"]), (4, 5), "a push after the third real prompt carries nothing")
        self.assertEqual((m["other_task_pushed"], m["other_task"], m["pairs"]), (1, 1, 2))
        self.assertEqual(m["prompts"], 4, "the task notification is no real prompt and needs no label")
        n = public.numbers("0.0.0", memories, sessions, r)
        v = n["gate_alone"]
        self.assertEqual(v["precision"], dict(numerator=1, denominator=5, gate=dict(numerator=1, denominator=3),
                                              pick=dict(numerator=0, denominator=2)))
        self.assertEqual(v["false_injections"], dict(numerator=2, denominator=5, gate=1, pick=1))
        self.assertEqual(v["nothing_cases_injected"], dict(numerator=1, denominator=1))
        self.assertEqual(v["useful_not_delivered"], dict(numerator=1, denominator=4))
        self.assertEqual(v["deliveries"], dict(gate=3, pick=2, habit_list=2))
        self.assertEqual(v["latency"], dict(p50_ms=9.0, p95_ms=30.0, prompts=4))
        self.assertEqual((n["picks"], n["default_install"]), (dict(ran=False), None))
        self.assertRegex(n["date"], r"^\d{4}-\d\d-\d\d$")
        self.assertIn("run on %s (UTC) on %s, no picks." % (n["date"], n["platform"]), public.table(n))
        self.assertIn("| Precision | 20%, 1 of 5 | not run |", public.table(n))
        self.assertIn("Picks did not run (--no-picks)", public.table(n))
        jobs = dict(jobs=4, model_calls=4, model="made-up", tokens_in=3600, tokens_out=48, delivered=2, chose_none=1,
                    dropped=dict(no_tool_call=1), errors={})
        n = public.numbers("0.0.0", memories, sessions, silent(sessions), dict(r, jobs=jobs), 12)
        self.assertEqual(n["picks"], dict(jobs, ran=True, seconds=12))
        self.assertIn("| Precision | 0 of 0 | 20%, 1 of 5 (gate 1 of 3, pick 0 of 2) |", public.table(n))
        self.assertIn("picks by made-up.", public.table(n))
        self.assertIn("Picks ran through made-up in 12 s: 4 jobs, 4 model calls", public.table(n))
        self.assertIn("can differ between two runs", public.table(n))

    def test_a_label_for_a_memory_the_set_lacks_stops_the_run(self):
        root = tiny_set()
        self.addCleanup(shutil.rmtree, root)
        os.remove(os.path.join(root, "memories", "app", "export-null-rows.md"))
        with self.assertRaises(SystemExit) as stop:
            public.load(root)
        self.assertIn("app/export-null-rows", str(stop.exception))

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_a_tiny_set_through_the_binary(self):
        root = tiny_set()
        self.addCleanup(shutil.rmtree, root)
        memories, sessions = public.load(root)
        world = harness.HOME, tempfile.tempdir
        r = public.replay(BINARY, memories, sessions, root)
        self.assertEqual((harness.HOME, tempfile.tempdir), world, "the replay puts both back")
        self.assertEqual((r["pushed"], r["errors"], r["habits"], r["jobs"]), ({"two"}, [], {}, None))
        self.assertEqual(sorted(r["got"]["one", 0]["gate"]), ["app/export-null-rows", "builtin/app/export-owner"],
                         "not the fact dated after the prompt, and not the pointer to a file the tree lacks")
        self.assertEqual(sorted(r["got"]["two", 0]["gate"]), ["app/export-null-rows", "app/export-review-state", "builtin/app/export-owner"],
                         "the dated fact is there from its date on, and a new session has an empty ledger")
        self.assertEqual(r["got"]["two", 1], dict(gate=[], pick=[]), "a task notification gets no recall")
        self.assertEqual(len(r["timings"]), 4)
        m = public.measure(sessions, r)
        self.assertEqual((m["carried"], m["identifiers"]), (4, 5), "the absolute path of the transcript is carried")
        self.assertEqual((m["other_task_pushed"], m["other_task"], m["pick", "injections"]), (0, 1, 0))

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_a_tiny_set_as_a_default_install_with_a_made_up_model(self):
        root = tiny_set()
        self.addCleanup(shutil.rmtree, root)
        memories, sessions = public.load(root)
        asked = lambda text: text.rsplit("## Prompt\n", 1)[-1]
        _, sent = test_harness.HarnessTest.provider(
            self, lambda text: "filler-3" if asked(text).startswith("run the tests") else "small-prs")
        gate, r = public.replay(BINARY, memories, sessions, root), public.replay(BINARY, memories, sessions, root, picks=True)
        self.assertEqual(r["errors"], [])
        self.assertEqual({k: x["gate"] for k, x in r["got"].items()}, {k: x["gate"] for k, x in gate["got"].items()},
                         "no pick of this set changes what the gate injects")
        self.assertEqual(r["habits"], dict(one=["global/small-prs"], two=["global/small-prs"], other=["global/small-prs"]),
                         "the habit list holds the preference at every session start")
        self.assertEqual({k: x["pick"] for k, x in r["got"].items() if x["pick"]}, {("one", 0): ["global/small-prs"]},
                         "the pick reaches the one turn that has a tool call")
        self.assertEqual(r["jobs"], dict(jobs=4, model_calls=4, model=r["jobs"]["model"], tokens_in=3600, tokens_out=48,
                                         delivered=1, chose_none=0, ms=r["jobs"]["ms"], dropped=dict(no_tool_call=3), errors={}),
                         "a job for each real prompt, none for the task notification")
        self.assertTrue(r["jobs"]["model"], "the model that the binary asked the Plan provider for")
        requests = [x for x in sent if x]
        self.assertEqual(len(requests), 4)
        self.assertIn("## Session so far, newest turn first\n[user] Build ABC-12 so exports stop failing on empty rows\n[tool] Read ",
                      requests[1])
        if not public.scratch_dir().startswith(public.REPO):
            self.assertFalse([x for x in requests if os.path.expanduser("~") in x or public.HOME in x],
                             "a request holds no path of this machine's home when the scratch world is outside it")
        m = public.measure(sessions, r)
        self.assertEqual((m["pick", "injections"], m["pick", "false"], m["habit_lines"]), (1, 0, 3))
        self.assertEqual(m["not_delivered"], public.measure(sessions, gate)["not_delivered"],
                         "no label of the tiny set names the preference")

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_a_picked_crowd_memory_counts_as_not_useful(self):
        root, out = tiny_set(), tempfile.mkdtemp()
        for folder in (root, out):
            self.addCleanup(shutil.rmtree, folder)
        os.makedirs(os.path.join(root, "crowd"))
        with open(os.path.join(root, "crowd", "app.json"), "w") as fh:
            json.dump([dict(name=name, type="decision", description="Parrots sleep", body="Parrots sleep at noon.")
                       for name in ("parrot-naps", "parrot-left-out")], fh)
        test_harness.HarnessTest.provider(self, lambda text: "parrot-naps")
        cases, numbers = os.path.join(out, "cases.jsonl"), os.path.join(out, "numbers.json")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            public.main(["--binary", BINARY, "--crowd", "1", "--cases", cases, "--json", numbers], root)
        with open(cases) as fh:
            lines = [json.loads(line) for line in fh]
        self.assertEqual(len(lines), 4, "one line per case")
        self.assertEqual(lines[0], dict(session="one", prompt_id="p1", near_miss=["app/export-old-home"], gate=lines[0]["gate"],
                                        useful=["app/export-null-rows", "builtin/app/export-owner"],
                                        pick=["crowd/app/parrot-naps"]))
        with open(numbers) as fh:
            n = json.load(fh)
        self.assertEqual((n["set"]["memories"], n["set"]["crowd"]), (15, 1))
        self.assertEqual(n["default_install"]["precision"]["pick"], dict(numerator=0, denominator=1))
        self.assertIn("2 handoff pairs, and 1 crowd memories in each repo.", printed.getvalue())

    def test_the_scratch_world_is_in_a_folder_that_names_nobody(self):
        runtime = tempfile.mkdtemp(dir=public.scratch_dir())
        self.addCleanup(shutil.rmtree, runtime)
        noise = os.path.join(runtime, "tmp", "x")
        os.makedirs(noise)
        with unittest.mock.patch.object(tempfile, "gettempdir", lambda: "/tmp"):
            with unittest.mock.patch.dict(os.environ, XDG_RUNTIME_DIR=runtime):
                self.assertEqual(public.scratch_dir(), os.path.realpath(runtime), "/tmp/ is noise to the binary")
            with unittest.mock.patch.dict(os.environ, XDG_RUNTIME_DIR=noise):
                self.assertNotEqual(public.scratch_dir(), os.path.realpath(noise), "and so is a folder below a tmp/")
            with unittest.mock.patch.dict(os.environ, XDG_RUNTIME_DIR=os.path.expanduser("~")):
                self.assertNotEqual(public.scratch_dir(), os.path.realpath(os.path.expanduser("~")), "the home names its user")

    @unittest.skipUnless(sys.platform == "darwin", "macOS has a per-user temporary directory")
    def test_scratch_outside_a_tmp_checkout(self):
        with tempfile.TemporaryDirectory() as root:
            with unittest.mock.patch.object(public, "REPO", os.path.join(root, "tmp", "clone")), \
                    unittest.mock.patch.object(tempfile, "gettempdir", return_value="/tmp"), \
                    unittest.mock.patch.dict(os.environ, XDG_RUNTIME_DIR="/tmp"):
                self.assertNotIn("/tmp/", public.scratch_dir())

    def test_the_time_of_a_pick_leaves_out_the_jobs_with_no_model_call(self):
        events = [dict(event="pick", session="s", prompt_id="t%d" % i, tokens_in=9, ms=100 * i) for i in range(1, 11)]
        events += [dict(event="pick", session="s", prompt_id="t11", skip="cap", ms=1), dict(event="recall", ms=9000)]
        self.assertEqual(public.pick_jobs([], events, [], {})["ms"], dict(p50=600, p90=1000))

    def test_pick_jobs_count_each_job_that_did_not_end_cleanly(self):
        job = lambda sid, **more: dict(dict(event="pick", session=sid, prompt_id="t0", memory=None, skip=None), **more)
        events = [job("a"), job("b", skip="error", error="made-up failure in /made-up/place")]
        waits = {("a", "t0"): events[0], ("b", "t0"): events[1], ("d", "t0"): None,
                 ("c", "t0"): dict(event="pick", session="c", memory=None, skip="error", error="no pick line in 30 s")}
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            jobs = public.pick_jobs([], events, ["made-up", "made-up"], waits)
        self.assertEqual((jobs["jobs"], jobs["chose_none"], jobs["errors"]), (2, 1, dict(failed=1, missing=1, timed_out=1)))
        self.assertNotIn("/made-up/place", json.dumps(jobs), "the error text of a job stays out of the result")
        self.assertEqual(said.getvalue().splitlines(), [
            "pick job b t0 failed: made-up failure in /made-up/place", "pick job c t0 timed_out: no pick line in 30 s",
            "pick job d t0 missing: no log line"])

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_a_failed_pick_job_fails_the_run(self):
        root, fake, out = tiny_set(), tempfile.mkdtemp(), tempfile.mkdtemp()
        for folder in (root, fake, out):
            self.addCleanup(shutil.rmtree, folder)
        with open(os.path.join(fake, "claude"), "w") as fh:
            fh.write("#!%s\nimport json, sys\nif sys.argv[1] == 'auth':\n    sys.exit(0)\n"
                     "if sys.stdin.read().rsplit('## Prompt\\n', 1)[-1].startswith('run the tests'):\n"
                     "    sys.exit(1)\n"
                     "print(json.dumps(dict(type='result', is_error=False, result='{\"ids\":[]}', structured_output=dict(ids=[]), "
                     "usage=dict(input_tokens=900, output_tokens=12))))\n" % sys.executable)
        os.chmod(os.path.join(fake, "claude"), 0o755)
        self.addCleanup(setattr, harness, "PICK_WAIT", harness.PICK_WAIT)
        harness.PICK_WAIT = 30
        printed, said, numbers = io.StringIO(), io.StringIO(), os.path.join(out, "numbers.json")
        with unittest.mock.patch.dict(os.environ, PATH=fake + ":/usr/bin:/bin"), contextlib.redirect_stdout(printed), \
                contextlib.redirect_stderr(said), self.assertRaises(SystemExit) as stop:
            public.main(["--binary", BINARY, "--json", numbers], root)
        self.assertEqual(str(stop.exception), "1 pick job(s) did not end cleanly; wrote no file to " + numbers,
                         "a text makes the exit code 1")
        self.assertFalse(os.path.exists(numbers))
        self.assertEqual(printed.getvalue().splitlines()[0],
                         "FAILED RUN: 1 pick job did not end cleanly (failed 1), so the default install's numbers are not a result.")
        self.assertIn("3 chose no memory, dropped: none; errors: failed 1.", printed.getvalue())
        self.assertEqual(said.getvalue(), "pick job one t1 failed: claude exit 1\n")
        self.assertNotIn("claude exit 1", printed.getvalue(), "the error text of a job goes to stderr only")

    def test_the_published_table_is_the_table_of_the_published_numbers(self):
        with open(os.path.join(public.SET, "result.json")) as numbers, open(os.path.join(public.SET, "RESULTS.md")) as table:
            self.assertEqual(public.table(json.load(numbers)) + "\n", table.read())

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_picks_without_a_login_stop_the_run_and_name_the_flag(self):
        root = tiny_set()
        self.addCleanup(shutil.rmtree, root)
        memories, sessions = public.load(root)
        for claude in (None, "#!/bin/sh\nexit 1\n"):
            folder = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, folder)
            if claude:
                with open(os.path.join(folder, "claude"), "w") as fh:
                    fh.write(claude)
                os.chmod(os.path.join(folder, "claude"), 0o755)
            with unittest.mock.patch.dict(os.environ, PATH=folder + ":/usr/bin:/bin"), self.assertRaises(SystemExit) as stop:
                public.replay(BINARY, memories, sessions, root, picks=True)
            self.assertIn("--no-picks", str(stop.exception))
            self.assertIn("logged in", str(stop.exception))

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_two_runs_of_the_gate_alone_give_the_same_counts(self):
        memories, sessions = public.load()
        runs = []
        for _ in range(2):
            n = public.numbers("", memories, sessions, public.replay(BINARY, memories, sessions))
            self.assertEqual(n["gate_alone"]["latency"].pop("prompts"), n["set"]["cases"])
            del n["gate_alone"]["latency"], n["date"]
            runs.append(n)
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[0]["gate_alone"]["binary_errors"], 0)


if __name__ == "__main__":
    unittest.main()
