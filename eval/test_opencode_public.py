#!/usr/bin/env python3
"""public.py --opencode: the public eval set as OpenCode sessions. Nothing here runs picks or an OpenCode server."""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
import unittest.mock

import harness
import public
import test_public

BINARY = harness.BINARY
NOTIFIED = ("lanternfish-01", "quillcart-03")


def as_opencode(case, sessions):
    folder = tempfile.mkdtemp()
    case.addCleanup(shutil.rmtree, folder)
    return public.as_opencode(sessions, folder)


class OpencodeRows(unittest.TestCase):
    def test_a_tool_call_takes_its_opencode_form(self):
        _, sessions = public.load()
        rows = [row for s in as_opencode(self, sessions) for row in harness.read(s["path"])]
        self.assertEqual({row["type"] for row in rows}, {"user", "synthetic", "assistant", "idle"})
        tools = [part for row in rows for part in row.get("parts", []) if part["type"] == "tool"]
        count = {name: sum(part["name"] == name for part in tools) for name in ("shell", "read", "edit", "write")}
        self.assertEqual(count, dict(shell=94, read=38, edit=42, write=4))
        self.assertEqual(sum(count.values()), len(tools))
        for part in tools:
            self.assertEqual(part["state"]["status"], "completed")
            self.assertIn("command" if part["name"] == "shell" else "path", part["state"]["input"])

    def test_a_task_notification_is_a_synthetic_message_that_no_hook_runs_for(self):
        _, sessions = public.load()
        there = {s["sid"]: s for s in as_opencode(self, sessions)}
        for s in sessions:
            notes = [t for t in there[s["sid"]]["turns"] if not t["real"]]
            self.assertEqual(bool(notes), s["sid"] in NOTIFIED)
            kinds = [row["type"] for row in harness.read(there[s["sid"]]["path"]) if "<task-notification>" in json.dumps(row)]
            self.assertEqual(kinds, ["synthetic"] * len(notes))
            self.assertEqual(len(there[s["sid"]]["turns"]), len(s["turns"]))

    def test_the_rows_go_into_the_tables_of_the_recorded_version(self):
        _, sessions = public.load()
        s = as_opencode(self, sessions[:1])[0]
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        env = dict(OPENCODE_DB=os.path.join(folder, "data", "opencode.db"))
        state = dict(pos=0, done=0)
        for upto in (3, s["end_line"]):
            harness.copy_rows(env, s, state, upto, [])
        with contextlib.closing(sqlite3.connect(env["OPENCODE_DB"])) as db:
            got = db.execute("SELECT session_id, seq, type FROM session_message ORDER BY seq").fetchall()
            parts = db.execute("SELECT count(*) FROM session_part").fetchone()[0]
        rows = harness.read(s["path"])
        self.assertEqual(got, [("ses_" + s["sid"], n + 1, row["type"]) for n, row in enumerate(rows)])
        self.assertEqual(parts, sum(len(row.get("parts", [])) for row in rows))


@unittest.skipUnless(os.path.exists(BINARY), "needs cargo build --release, or MONOT_BINARY")
class OpencodeRun(unittest.TestCase):
    def test_the_gate_alone_gives_the_counts_of_the_codex_run(self):
        memories, sessions = public.load()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        runs = []
        for agent, there in (("codex", public.as_codex(sessions, folder)), ("opencode", as_opencode(self, sessions))):
            r = public.replay(BINARY, memories, there, **{agent: True})
            self.assertEqual((r["errors"], r["unread"]), ([], 0), agent)
            runs.append(public.numbers("", memories, there, r)["gate_alone"])
            self.assertEqual(runs[-1].pop("latency")["prompts"], 93)
        self.assertEqual(*runs)

    def test_a_run_says_its_coding_agent_and_writes_no_file_in_the_set(self):
        root = test_public.tiny_set()
        self.addCleanup(shutil.rmtree, root)
        before = sorted(os.listdir(root))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            public.main(["--opencode", "--no-picks", "--binary", BINARY], root)
        self.assertIn("on the public eval set as OpenCode sessions", out.getvalue())
        self.assertNotIn("Claude", out.getvalue())
        self.assertEqual(sorted(os.listdir(root)), before)

    def test_a_run_with_picks_or_as_codex_too_stops_before_the_replay(self):
        for more in ([], ["--no-picks", "--codex"]):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
                public.main(["--opencode", *more, "--binary", BINARY])
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("--opencode takes --no-picks", err.getvalue())


if __name__ == "__main__":
    unittest.main()
