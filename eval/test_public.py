#!/usr/bin/env python3
import json
import os
import re
import shutil
import tempfile
import unittest

import harness
import public

BINARY = os.environ.get("MONOT_BINARY") or harness.BINARY
CWD = public.HOME + "/code/app"
FACT = "---\nname: %s\ndescription: %s\nmetadata:\n  type: %s\nsource: %s\n---\n\n%s\n"


def user(ts, text, branch, pid):
    return dict(type="user", timestamp=ts, cwd=CWD, gitBranch=branch, entrypoint="cli", promptId=pid,
                message=dict(role="user", content=text))


def said(ts, text, branch, mid):
    return dict(type="assistant", timestamp=ts, gitBranch=branch,
                message=dict(id=mid, role="assistant", content=[dict(type="text", text=text)]))


ONE = [
    user("2026-01-05T10:00:00Z", "Build ABC-12 so exports stop failing on empty rows", "feat-a", "p1"),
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


def silent(sessions):
    return {(s["sid"], i): [] for s in sessions for i in range(len(s["turns"]))}


class PublicSetTest(unittest.TestCase):
    def test_the_set_holds_the_minimums_and_every_label_fits(self):
        memories, sessions = public.load()
        by_sid = {s["sid"]: s for s in sessions}
        m = public.measure(sessions, silent(sessions), {}, set())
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

    def test_measure_counts_each_number(self):
        root = tiny_set()
        self.addCleanup(shutil.rmtree, root)
        memories, sessions = public.load(root)
        self.assertEqual([s["sid"] for s in sessions], ["one", "two", "other"])
        self.assertEqual(len(memories), 15)
        got = dict(silent(sessions))
        got["one", 0] = ["app/export-null-rows", "app/export-old-home", "app/filler-1"]
        got["other", 0] = ["global/small-prs", "app/filler-2"]
        record = dict(prompt=2, text="## Identifiers\ntickets: ABC-12\nprs: #345\ncommits: abc1234def\npaths: src/export.py\n")
        late = dict(prompt=4, text="paths: src/never-named.py\n")
        m = public.measure(sessions, got, dict(two=[record, late]), {"two", "other"})
        self.assertEqual((m["useful_injections"], m["injections"]), (1, 5), "precision")
        self.assertEqual((m["false"], m["false_cases"], m["nothing"]), (2, 1, 1), "each injection on a case with no useful memory")
        self.assertEqual((m["misses"], m["useful"]), (2, 3), "a useful memory that the session already got is not due again")
        self.assertEqual((m["near_miss_injections"], m["near_misses"], m["near_miss_prompts"]), (1, 1, 1))
        self.assertEqual((m["carried"], m["identifiers"]), (4, 5), "a push after the third real prompt carries nothing")
        self.assertEqual((m["other_task_pushed"], m["other_task"], m["pairs"]), (1, 1, 2))
        self.assertEqual(m["prompts"], 4, "the task notification is no real prompt and needs no label")
        n = public.numbers("0.0.0", memories, sessions, m, [5.0, 7.0, 9.0, 30.0], [])
        self.assertEqual(n["precision"], dict(numerator=1, denominator=5))
        self.assertEqual(n["false_injections"], dict(numerator=2, denominator=5))
        self.assertEqual(n["nothing_cases_injected"], dict(numerator=1, denominator=1))
        self.assertEqual(n["latency"], dict(p50_ms=9.0, p95_ms=30.0, prompts=4))
        self.assertIn("| Precision | 20% | 1 of 5 injections", public.table(n))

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
        got, pushes, pushed, timings, errors = public.replay(BINARY, memories, sessions, root)
        self.assertEqual((harness.HOME, tempfile.tempdir), world, "the replay puts both back")
        self.assertEqual(pushed, {"two"})
        self.assertEqual(errors, [])
        self.assertEqual(sorted(got["one", 0]), ["app/export-null-rows", "builtin/app/export-owner"],
                         "not the fact dated after the prompt, and not the pointer to a file the tree lacks")
        self.assertEqual(sorted(got["two", 0]), ["app/export-null-rows", "app/export-review-state", "builtin/app/export-owner"],
                         "the dated fact is there from its date on, and a new session has an empty ledger")
        self.assertEqual(got["two", 1], [], "a task notification gets no recall")
        self.assertEqual(len(timings), 4)
        m = public.measure(sessions, got, pushes, pushed)
        self.assertEqual((m["carried"], m["identifiers"]), (4, 5), "the absolute path of the transcript is carried")
        self.assertEqual((m["other_task_pushed"], m["other_task"]), (0, 1))

    @unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_two_runs_of_the_set_give_the_same_counts(self):
        memories, sessions = public.load()
        runs = []
        for _ in range(2):
            got, pushes, pushed, timings, errors = public.replay(BINARY, memories, sessions)
            n = public.numbers("", memories, sessions, public.measure(sessions, got, pushes, pushed), timings, errors)
            self.assertEqual(n["latency"].pop("prompts"), n["set"]["cases"])
            del n["latency"]
            runs.append(n)
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[0]["binary_errors"], 0)


if __name__ == "__main__":
    unittest.main()
