#!/usr/bin/env python3
import json
import os
import tempfile
import unittest
import unittest.mock

import harness
import same_rows

ROW = dict(day="2026-01-05", written_at=1, versions=["0.28.0"], sessions=1, prompts=2)
USES = dict(address="global/small-prs", delivered=1, used=1, sessions_used=1, last_used="2026-01-05")


def put(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.writelines(json.dumps(line, separators=(",", ":")) + "\n" for line in lines)


class SameRows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def made_up(self, name, rows, uses):
        home = os.path.join(self.tmp, name)
        put(os.path.join(home, "stats", "daily.jsonl"), rows)
        put(os.path.join(home, "uses.jsonl"), uses)
        return home

    def test_two_homes_that_differ_only_in_written_at_are_equal(self):
        a = self.made_up("a", [ROW], [USES])
        b = self.made_up("b", [dict(ROW, written_at=999)], [USES])
        self.assertEqual(same_rows.differences(a, b), [])

    def test_a_field_a_day_or_a_use_that_differs_is_named(self):
        a = self.made_up("a", [ROW, dict(ROW, day="2026-01-06")], [USES])
        b = self.made_up("b", [dict(ROW, prompts=3, codex={})], [dict(USES, used=0)])
        self.assertEqual(same_rows.differences(a, b), ["daily.jsonl 2026-01-05: codex, prompts", "daily.jsonl 2026-01-06: one side",
                                                       "uses.jsonl differs"])

    def test_the_same_values_in_other_bytes_are_not_equal(self):
        a, b = self.made_up("a", [ROW], [USES]), self.made_up("b", [ROW], [USES])
        with open(os.path.join(b, "stats", "daily.jsonl"), "w") as fh:
            fh.write(json.dumps(ROW) + "\n")
        self.assertEqual(same_rows.differences(a, b), ["daily.jsonl 2026-01-05: the bytes"])

    def test_no_rows_is_not_equal(self):
        a, b = self.made_up("a", [], []), self.made_up("b", [], [])
        self.assertEqual(same_rows.differences(a, b), ["daily.jsonl has no row"])

    @unittest.skipUnless(os.path.exists(harness.BINARY), "needs cargo build --release, or MONOT_BINARY")
    def test_both_binaries_count_a_copy_and_the_home_stays_as_it_was(self):
        home = self.made_up("home", [dict(ROW, prompts=77, written_at=9999999999999)], [])
        put(os.path.join(home, "log", "monot.jsonl"), [dict(event="recall", session="s1", at=1767607200000)])
        before = self.tree(home)
        user = os.path.join(self.tmp, "user")
        with unittest.mock.patch.dict(os.environ, HOME=user, CODEX_HOME=os.path.join(user, ".codex")):
            self.assertEqual(same_rows.run(harness.BINARY, harness.BINARY, home), [])
            self.assertEqual(same_rows.run("/usr/bin/true", harness.BINARY, home), ["daily.jsonl 2026-01-05: one side"])
        self.assertEqual(self.tree(home), before)
        self.assertFalse(os.path.exists(user), "no ~/.claude and no ~/.codex appears")

    def tree(self, home):
        out = {}
        for folder, _, names in os.walk(home):
            for name in names:
                with open(os.path.join(folder, name), "rb") as fh:
                    out[os.path.relpath(os.path.join(folder, name), home)] = fh.read()
        return out


if __name__ == "__main__":
    unittest.main()
