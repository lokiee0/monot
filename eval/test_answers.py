import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import answers


def claude(answer, queries):
    calls, results = [], []
    for i, (query, result) in enumerate(queries):
        calls.append(dict(type="tool_use", id=str(i), name="mcp__monot__recall", input=dict(query=query)))
        results.append(dict(type="tool_result", tool_use_id=str(i), content=result))
    usage = dict(input_tokens=10, cache_creation_input_tokens=2, cache_read_input_tokens=3, output_tokens=5)
    return [dict(type="assistant", message=dict(content=calls, usage=usage)),
            dict(type="user", message=dict(content=results)), dict(type="result", result=answer, usage=usage)]


def codex(answer, queries):
    events = [dict(type="item.completed", item=dict(type="mcp_tool_call", tool="recall", arguments=dict(query=query),
                                                   result=dict(content=[dict(type="text", text=result)]) if result else None))
              for query, result in queries]
    if answer:
        events.append(dict(type="item.completed", item=dict(type="agent_message", text=answer)))
    return events + [dict(type="turn.completed", usage=dict(input_tokens=15, cached_input_tokens=3,
                                                           output_tokens=5, reasoning_output_tokens=2))]


class Score(unittest.TestCase):
    def test_answers_and_usage(self):
        case = answers.CASES["outdated"]
        log = [dict(event="pick", tokens_in=3, tokens_out=2), dict(event="deliver", tokens_in=3, tokens_out=2),
               dict(event="extract", tokens_in=8, tokens_out=1, reasoning=1)]
        for client, events in (("claude", claude), ("codex", codex)):
            for answer, right in [("UTF-8", True), ("UTF-16", False), ("UTF-16 and UTF-8", False), (None, False)]:
                row = answers.score(client, case, events(answer, []), log)
                self.assertEqual(row["correct"], right)
                self.assertEqual((row["client_tokens"], row["monot_tokens"], row["total_tokens"]), (20, 14, 34))
            for missing in ("input_tokens", "output_tokens"):
                data = events("UTF-8", [])
                del data[-1]["usage"][missing]
                self.assertEqual(answers.score(client, case, data, log)["total_tokens"], "unknown")
            missing = [dict(event="pick", tokens_in=1)]
            self.assertEqual(answers.score(client, case, events("UTF-8", []), missing)["total_tokens"], "unknown")

    def test_only_delivered_text_counts(self):
        case = answers.CASES["outdated"]
        old = case["memory"]
        address = answers.ADDRESS
        for client, events in (("claude", claude), ("codex", codex)):
            def seen(queries, injection="", pick=""):
                return answers.score(client, case, events("UTF-16", queries), [], injection, pick)["old_memory"]

            self.assertFalse(seen([(address, "No memory matches.")])["reached"])
            self.assertEqual(seen([(address, None)])["reached"], "unknown")
            self.assertTrue(seen([], injection=address)["injection"])
            self.assertTrue(seen([], pick=address)["pick"])
            self.assertTrue(seen([("export", address + ": " + old)])["search"])
            marked = seen([(address, "Warning: flagged as wrong\n---\n" + old)])
            self.assertTrue(marked["exact_warned"])
            self.assertFalse(marked["exact_unmarked"])
            self.assertTrue(seen([(address, "/scratch/export.md\n---\n" + old)])["exact_unmarked"])

    def test_unnecessary_calls_count_even_on_a_right_answer(self):
        for name, path in [("useful", "diagnosis.txt"), ("irrelevant", "export.txt")]:
            case = answers.CASES[name]
            for client, events in (("claude", claude), ("codex", codex)):
                data = events(case["expected"], [("export encoding", "ok")] if name == "irrelevant" else [])
                if client == "claude":
                    data[0]["message"]["content"].append(dict(type="tool_use", id="r", name="Read", input=dict(file_path=path)))
                else:
                    data.insert(0, dict(type="item.completed", item=dict(type="command_execution", command="cat " + path)))
                row = answers.score(client, case, data, [])
                self.assertTrue(row["correct"])
                self.assertEqual(row["unnecessary_calls"], 1 if name == "useful" else 2)


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = self.root / "calls"
        for client in answers.CLIENTS:
            program = self.root / client
            program.write_text("#!%s\n" % sys.executable + """
import json, os, sys
with open(%r, "a") as f:
    print(os.environ["HOME"], file=f)
if "login" in sys.argv:
    sys.exit()
if "--json-schema" in sys.argv or "--output-schema" in sys.argv:
    if "--json-schema" in sys.argv:
        schema = sys.argv[sys.argv.index("--json-schema") + 1]
    else:
        schema = open(sys.argv[sys.argv.index("--output-schema") + 1]).read()
    key = next(iter(json.loads(schema)["properties"]))
    result = json.dumps({key: []})
elif "--system-prompt" in sys.argv:
    system = sys.argv[sys.argv.index("--system-prompt") + 1]
    result = json.dumps({"facts" if '"facts"' in system else "decisions": []})
else:
    result = "TZ=UTC"
usage = dict(input_tokens=10, output_tokens=5, cache_creation_input_tokens=2, cache_read_input_tokens=3)
if os.path.exists(%r):
    del usage["output_tokens"]
if "claude" in sys.argv[0]:
    print(json.dumps(dict(type="result", result=result, structured_output=json.loads(result) if result.startswith("{") else None,
                          is_error=False, usage=usage)))
else:
    print(json.dumps(dict(type="item.completed", item=dict(type="agent_message", text=result))))
    print(json.dumps(dict(type="turn.completed", usage=usage)))
""" % (str(self.calls), str(self.root / "missing")))
            program.chmod(0o755)

    def invoke(self, *args):
        env = dict(HOME=str(self.root), PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                   MONOT_BINARY=answers.harness.BINARY)
        return subprocess.run([sys.executable, answers.__file__, *args], env=env, text=True, capture_output=True, timeout=30)

    def test_no_budget_or_delivery_never_calls_a_client(self):
        for args in ([], ["--budget", "0"]):
            run = self.invoke(*args)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("--budget", run.stderr)
        run = self.invoke("--delivery")
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = json.loads(run.stdout)["rows"]
        self.assertEqual(len(rows), 6)
        for row in rows:
            if row["case"] == "useful":
                self.assertEqual(row["useful"], 1)
            if row["case"] == "outdated":
                self.assertFalse(row["old_memory"]["injection"])
        self.assertFalse(self.calls.exists())

    def test_budget_stops_before_the_next_arm(self):
        run = self.invoke("--budget", "20")
        self.assertEqual(run.returncode, 1, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report["stopped"], "token budget reached")
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)
        self.assertEqual(len(report["rows"]), 12)
        self.assertEqual(report["rows"][0]["total_tokens"], 20)
        self.assertTrue(all(row["correct"] == row["total_tokens"] == "unmeasured" for row in report["rows"][1:]))

    def test_missing_usage_stops_before_the_next_arm(self):
        (self.root / "missing").touch()
        run = self.invoke("--budget", "10000")
        self.assertEqual(run.returncode, 1, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(report["rows"][0]["total_tokens"], "unknown")
        self.assertEqual(report["rows"][1]["total_tokens"], "unmeasured")
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_both_clients_with_the_binary_and_fake_models(self):
        run = self.invoke("--budget", "10000")
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        rows = json.loads(run.stdout)["rows"]
        for off, on in zip(rows[::2], rows[1::2]):
            for key in ("client", "model", "effort", "tools", "prompt", "files", "unnecessary"):
                self.assertEqual(off[key], on[key])
            self.assertEqual(off["monot_tokens"], 0)
            self.assertGreater(on["monot_tokens"], 0)
        self.assertEqual(len(set(self.calls.read_text().splitlines())), 12)
