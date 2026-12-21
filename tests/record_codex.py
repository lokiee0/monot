#!/usr/bin/env python3
"""Records the Codex transcripts that the reader tests of src/codex.rs read, into tests/codex/.

It drives a real Codex CLI (`codex app-server`) against a fake model server with made-up text, in a throwaway
CODEX_HOME, with no login and no real model call. Run it by hand, with the newest stable Codex, and read the diff:

    python3 tests/record_codex.py [path to codex]

It needs git, zstd and Codex. It never runs in CI.
"""
import datetime
import glob
import http.server
import itertools
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "codex")
APP_CODEX = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"
MODEL = "gpt-6.1-sol"
ANSWER = "Made-up final answer about the walrus export."
PATCH = "*** Begin Patch\n*** Update File: src/export.rs\n@@\n-fn walrus(){}\n+fn walrus(){ /* patched */ }\n*** End Patch\n"
PLAN = "Intro line.\n<proposed_plan>\n# Walrus plan\n- made-up step\n</proposed_plan>"
LONG_PASTE = "T:LONG " + "made-up walrus log line. " * 60
IDE = ("# Context from my IDE setup:\n\n## Active file: src/export.rs\n\n"
       "## My request for Codex:\nT:IDE give times in IST from now on")
HEARTBEAT = ("<heartbeat>\n  <automation_id>made-up</automation_id>\n  <instructions>\nT:HEART check the build\n"
             "  </instructions>\n</heartbeat>")
AUTOMATION = "Automation: Made-up nightly check\nAutomation ID: made-up\n\nT:AUTO check the build"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z")
START = datetime.datetime(2026, 1, 5, 10, 0, 0)
EPOCH = int(START.replace(tzinfo=datetime.timezone.utc).timestamp())

hold, held = threading.Event(), threading.Event()


def text_of(item):
    return " ".join(c.get("text", "") for c in item.get("content") or [] if isinstance(c, dict))


class Model(http.server.BaseHTTPRequestHandler):
    """A fake Responses API. The last prompt that starts with "T:" picks the reply."""
    n = 0
    # The request this many ahead is a turn that Codex started toward a goal: it completes the goal, or Codex goes on.
    goal_in = 0

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
        Model.n += 1
        k = Model.n
        items = [i for i in req.get("input", []) if isinstance(i, dict)]
        anchors = [j for j, i in enumerate(items) if i.get("role") == "user" and text_of(i).startswith("T:")]
        last = anchors[-1] if anchors else -1
        ask = text_of(items[last]) if anchors else ""
        Model.goal_in -= 1
        done = any("output" in str(i.get("type", "")) for i in items[last + 1:])
        tools = req.get("tools", []) + [t for i in items if i.get("type") == "additional_tools" for t in i.get("tools") or []]
        code_mode = "exec" in [t.get("name") for t in tools]
        def say(text, phase="final_answer"):
            return {"type": "message", "id": "msg_%d_%s" % (k, phase), "role": "assistant", "phase": phase,
                    "content": [{"type": "output_text", "text": text}]}

        def call(tool, args, namespace=None):
            if code_mode:
                name = "%s__%s" % (namespace, tool) if namespace else tool
                return {"type": "custom_tool_call", "id": "ctc_%d" % k, "call_id": "c%d" % k, "name": "exec",
                        "input": "text(JSON.stringify(await tools.%s(%s)))" % (name, json.dumps(args))}
            out = {"type": "function_call", "id": "fc_%d" % k, "call_id": "c%d" % k, "name": tool, "arguments": json.dumps(args)}
            if namespace:
                out["namespace"] = namespace
            return out

        out = [say(ANSWER)]
        if Model.goal_in == 0:
            out = [call("update_goal", {"status": "complete"})]
        elif ask.startswith("T:PLANMODE"):
            out = [say(PLAN)]
        elif not done:
            if ask.startswith("T:SHELL"):
                out = [say("I look at the made-up file first.", "commentary"), call("exec_command", {"cmd": "echo walrus-out"})]
            if ask.startswith("T:PATCH"):
                out = [{"type": "custom_tool_call", "id": "ctc_%d" % k, "call_id": "c%d" % k,
                        "name": "exec" if code_mode else "apply_patch",
                        "input": "text(await tools.apply_patch(%s))" % json.dumps(PATCH) if code_mode else PATCH}]
            if ask.startswith("T:MCP"):
                out = [call("recall", {"query": "made-up walrus"}, "mcp__monot")]
            if ask.startswith("T:SPAWN"):
                out = [call("spawn_agent", {"task_name": "helper", "message": "T:CHILD made-up task"}, "collaboration")]
            if ask.startswith("T:SETGOAL"):
                out = [call("create_goal", {"objective": "made-up goal of the model"})]
                Model.goal_in = 2
            if ask.startswith("T:WEB"):
                out = [{"type": "web_search_call", "id": "ws_%d" % k, "status": "completed",
                        "action": {"type": "search", "query": "made-up walrus"}}, say(ANSWER)]
        if ask.startswith("T:HOLD") and not hold.is_set():
            held.set()
            hold.wait(30)
        usage = {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 40}, "output_tokens": 10,
                 "output_tokens_details": {"reasoning_tokens": 3}, "total_tokens": 110}
        events = [{"type": "response.created", "response": {"id": "r%d" % k}}]
        events += [{"type": "response.output_item.done", "output_index": j, "item": i} for j, i in enumerate(out)]
        events += [{"type": "response.completed", "response": {"id": "r%d" % k, "usage": usage}}]
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for e in events:
            self.wfile.write(("event: %s\ndata: %s\n\n" % (e["type"], json.dumps(e))).encode())


def mcp_server():
    """The MCP server that Codex starts as `monot`: one tool, a made-up answer."""
    for line in sys.stdin:
        d = json.loads(line)
        if "id" not in d:
            continue
        r = {}
        if d.get("method") == "initialize":
            r = {"protocolVersion": d["params"]["protocolVersion"], "capabilities": {"tools": {}},
                 "serverInfo": {"name": "monot", "version": "0"}}
        if d.get("method") == "tools/list":
            r = {"tools": [{"name": "recall", "description": "Recall", "annotations": {"readOnlyHint": True},
                            "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}}}]}
        if d.get("method") == "tools/call":
            r = {"content": [{"type": "text", "text": "made-up memory"}]}
        print(json.dumps({"jsonrpc": "2.0", "id": d["id"], "result": r}), flush=True)


class Codex:
    """One `codex app-server` process and the calls on it."""

    def __init__(self, lab):
        self.lab, self.i, self.seen, self.q = lab, 0, [], queue.Queue()
        self.p = subprocess.Popen([lab.codex, "app-server"], cwd=lab.app, env=lab.env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        threading.Thread(target=lambda: [self.q.put(json.loads(l)) for l in self.p.stdout], daemon=True).start()
        self.call("initialize", clientInfo={"name": "record", "version": "0"}, capabilities={"experimentalApi": True})
        self.send({"method": "initialized"})

    def send(self, o):
        self.p.stdin.write(json.dumps(o) + "\n")
        self.p.stdin.flush()

    def until(self, wanted, seconds=40):
        for d in self.seen:
            if wanted(d):
                self.seen.remove(d)
                return d
        end = time.time() + seconds
        while True:
            d = self.q.get(timeout=max(0.01, end - time.time()))
            if wanted(d):
                return d
            self.seen.append(d)

    def call(self, method, **params):
        self.i += 1
        i = self.i
        self.send({"id": i, "method": method, "params": params})
        r = self.until(lambda d: d.get("id") == i and "method" not in d)
        if "error" in r:
            raise SystemExit("%s: %s" % (method, json.dumps(r["error"])))
        return r.get("result") or {}

    def thread(self, **params):
        return self.call("thread/start", cwd=self.lab.app, **params)["thread"]

    def done(self, tid):
        return self.until(lambda d: d.get("method") == "turn/completed" and d["params"]["threadId"] == tid)["params"]["turn"]

    def turn(self, tid, text, **params):
        self.call("turn/start", threadId=tid, input=[{"type": "text", "text": text}], **params)
        return self.done(tid)

    def stop(self):
        self.p.stdin.close()
        self.p.wait(20)


class Lab:
    def __init__(self, codex):
        self.codex = codex
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="record-codex-"))
        self.home, self.app = self.root + "/.codex", self.root + "/app"
        os.makedirs(self.home)
        os.makedirs(self.app + "/src")
        self.env = {"HOME": self.root, "CODEX_HOME": self.home, "TZ": "UTC", "LANG": "en_US.UTF-8", "SHELL": "/bin/sh",
                    "PATH": os.path.dirname(codex) + ":/usr/bin:/bin:/usr/sbin:/sbin", "MONOT_UPDATE": "0",
                    "GIT_AUTHOR_DATE": "2026-01-05T09:00:00Z", "GIT_COMMITTER_DATE": "2026-01-05T09:00:00Z"}
        with open(self.app + "/src/export.rs", "w") as f:
            f.write("fn walrus(){}\n")
        for args in (["init", "-q", "-b", "feat/abc-12"], ["remote", "add", "origin", "https://github.com/acme/app.git"],
                     ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"]):
            subprocess.run(["git", *args], cwd=self.app, env=self.env, check=True)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        with open(self.home + "/config.toml", "w") as f:
            f.write("""model = "%s"
model_provider = "stub"
approval_policy = "never"
sandbox_mode = "danger-full-access"
check_for_update_on_startup = false
[analytics]
enabled = false
[model_providers.stub]
name = "stub"
base_url = "http://127.0.0.1:%d/v1"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
[mcp_servers.monot]
command = "%s"
args = ["%s", "--mcp"]
[projects."%s"]
trust_level = "trusted"
""" % (MODEL, self.server.server_port, sys.executable, os.path.abspath(__file__), self.app))

    def files(self, tid):
        found = glob.glob(self.home + "/*sessions/**/rollout-*%s*.jsonl" % tid, recursive=True)
        return sorted(found, key=lambda p: p[-42:])


def record(lab):
    """Runs every case and returns the session id of each, by name."""
    sids = {}
    c = Codex(lab)

    t = c.thread()
    sids["main"] = tid = t["id"]
    for ask in ("T:SHELL run it", "T:PATCH edit it", "T:MCP ask the memory", "T:WEB look it up"):
        c.turn(tid, ask)
    c.turn(tid, "T:PLANMODE make a plan",
           collaborationMode={"mode": "plan", "settings": {"model": MODEL, "reasoning_effort": None, "developer_instructions": None}})
    c.turn(tid, "T:PLAIN out of plan mode",
           collaborationMode={"mode": "default", "settings": {"model": "gpt-5.5", "reasoning_effort": None, "developer_instructions": None}})
    c.call("thread/shellCommand", threadId=tid, command="echo own-walrus")
    c.done(tid)
    running = c.call("turn/start", threadId=tid, input=[{"type": "text", "text": "T:HOLD start the build"}])["turn"]["id"]
    held.wait(30)
    c.call("turn/steer", threadId=tid, expectedTurnId=running, input=[{"type": "text", "text": "T:STEER and run the tests"}])
    hold.set()
    c.done(tid)

    sids["triggers"] = tid = c.thread()["id"]
    c.turn(tid, "T:PLAIN typed")
    c.turn(tid, HEARTBEAT, turnTrigger="automation_heartbeat_scheduled")
    c.turn(tid, AUTOMATION)
    c.turn(tid, "T:HANDOFF go on with this", turnTrigger="thread_handoff")
    c.turn(tid, "T:EXEC from a script", turnTrigger="exec")
    c.turn(tid, "T:NEW from a later Codex", turnTrigger="made_up_trigger")
    c.turn(tid, IDE)
    c.turn(tid, LONG_PASTE)

    sids["goal"] = tid = c.thread()["id"]
    Model.goal_in = 1
    c.call("thread/goal/set", threadId=tid, objective="made-up goal typed first", status="active")
    c.done(tid)
    c.turn(tid, "T:PLAIN after the goal")
    c.turn(tid, "T:SETGOAL work on it until it is done")
    c.done(tid)

    sids["review"] = tid = c.thread()["id"]
    c.turn(tid, "T:PLAIN before the review")
    with open(lab.app + "/src/review.rs", "w") as f:
        f.write("fn made_up(){}\n")
    c.call("review/start", threadId=tid, target={"type": "uncommittedChanges"}, delivery="inline")
    c.done(tid)
    c.turn(tid, "T:PLAIN after the review")
    os.remove(lab.app + "/src/review.rs")

    sids["back"] = tid = c.thread()["id"]
    c.turn(tid, "T:PLAIN one")
    c.turn(tid, "T:PLAIN two")
    three = c.turn(tid, "T:PLAIN three, undone")
    c.call("thread/revert", threadId=tid, beforeTurnId=three["id"])
    c.turn(tid, "T:PLAIN four")
    five = c.turn(tid, "T:PLAIN five, undone")
    c.call("thread/revert", threadId=tid, beforeTurnId=five["id"])
    c.turn(tid, "T:PLAIN six")

    sids["fork"] = fork = c.call("thread/fork", threadId=sids["back"])["thread"]["id"]
    c.turn(fork, "T:PLAIN in the fork")

    sids["archived"] = tid = c.thread()["id"]
    c.turn(tid, "T:PLAIN then archived")
    c.call("thread/archive", threadId=tid)

    sids["packed"] = tid = c.thread()["id"]
    c.turn(tid, "T:SHELL then packed")

    sids["side"] = tid = c.thread(threadSource="tui_side_chat")["id"]
    c.turn(tid, "T:PLAIN in a side chat")

    sids["parent"] = tid = c.thread()["id"]
    c.turn(tid, "T:SPAWN a helper")
    child = c.until(lambda d: d.get("method") == "turn/completed" and d["params"]["threadId"] != tid)["params"]["threadId"]
    sids["subagent"] = child
    c.stop()

    before = set(glob.glob(lab.home + "/sessions/**/*.jsonl", recursive=True))
    subprocess.run([lab.codex, "exec", "T:PLAIN from codex exec"], cwd=lab.app, env=lab.env, check=True,
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    new, = set(glob.glob(lab.home + "/sessions/**/*.jsonl", recursive=True)) - before
    sids["exec"] = UUID.findall(new)[-1]
    return sids


def scrub(lab, sids):
    """Rewrites every transcript of the cases into OUT with made-up paths, ids and times."""
    files = {name: lab.files(tid) for name, tid in sids.items()}
    raw = {p: open(p, "rb").read() for paths in files.values() for p in paths}
    text = b"".join(raw.values()).decode()

    ids = {}
    for n, (name, tid) in enumerate(sids.items(), 1):
        ids[tid] = "00000000-0000-7000-8000-%08d%04d" % (0, n * 100)
        newer = sorted(UUID.findall(os.path.basename(p))[-1] for p in files[name][1:])
        for k, new in enumerate(newer, 1):
            ids[new] = "00000000-0000-7000-8000-%08d%04d" % (0, n * 100 + k)
    for n, other in enumerate(sorted(set(UUID.findall(text)) - set(ids)), 1):
        ids[other] = "00000000-0000-7000-9000-%012d" % n
    # Times go by line: two events can fall in one millisecond in one run and not in the next.
    seconds, stamp = itertools.count(), ""

    def clean(value, key=""):
        if isinstance(value, dict):
            return {clean(k): clean(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(v, key) for v in value]
        if isinstance(value, str):
            if key == "process_id":
                return "1000"
            if key == "agent_nickname":
                return "Walrus"
            value = value.replace(lab.root, "/home/dev")
            value = UUID.sub(lambda m: ids.get(m[0], m[0]), value)
            value = STAMP.sub(stamp, value)
            if len(value) > 600 and "made-up" not in value:
                return "Made-up text in place of Codex's own."
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if key.endswith(("_at", "At", "_time", "_at_ms")):
                return EPOCH * (1000 if key.endswith("_ms") else 1)
            if key.endswith("_ms") or key == "nanos":
                return 1000
        return value

    def line(o):
        nonlocal stamp
        stamp = (START + datetime.timedelta(seconds=next(seconds))).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        p = o.get("payload") or {}
        if o["type"] == "session_meta":
            p["base_instructions"] = {"text": "Made-up system instructions."}
        # The reader reads none of these, and they hold Codex's own prompt texts and tool descriptions.
        if o["type"] in ("response_item", "compacted", "world_state"):
            o["payload"] = {"type": p["type"]} if "type" in p else {}
        if "timezone" in p:
            p["timezone"] = "Etc/UTC"
        if "current_date" in p:
            p["current_date"] = "2026-01-05"
        return json.dumps(clean(o), separators=(",", ":"), ensure_ascii=False).encode() + b"\n"

    out = {p: [line(json.loads(l)) for l in data.splitlines()] for p, data in raw.items()}
    # Going back names a byte of an older file, which moved with the new paths and texts.
    for p, data in raw.items():
        first = json.loads(out[p][0])
        base = first["payload"].get("history_base")
        if not base:
            continue
        old_id = next(k for k, v in ids.items() if v == base["thread_id"])
        older, = [q for q in raw if os.path.basename(q).endswith(old_id + ".jsonl")]
        kept = raw[older][:base["end_byte_offset"]]
        assert kept.endswith(b"\n"), "history_base ends inside a line"
        base["end_byte_offset"] = len(b"".join(out[older][:kept.count(b"\n")]))
        out[p][0] = json.dumps(first, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"

    shutil.rmtree(OUT, ignore_errors=True)
    firsts = []
    for name, paths in files.items():
        for p in paths:
            if name in ("side", "parent", "subagent", "exec"):
                if name != "parent":
                    firsts.append(out[p][0])
                continue
            if name == "main":
                firsts.insert(0, out[p][0])
            base = UUID.sub(lambda m: ids[m[0]], os.path.basename(p))
            base = re.sub(r"^rollout-[\dT-]{19}", "rollout-" + START.strftime("%Y-%m-%dT%H-%M-%S"), base)
            where = "archived_sessions" if name == "archived" else "sessions/2026/01/05"
            os.makedirs("%s/%s" % (OUT, where), exist_ok=True)
            to = "%s/%s/%s" % (OUT, where, base)
            with open(to, "wb") as f:
                f.write(b"".join(out[p]))
            if name == "packed":
                subprocess.run(["zstd", "-q", "-19", "--rm", to], check=True)
    with open(OUT + "/first_lines.jsonl", "wb") as f:
        f.write(b"".join(firsts))


def main():
    codex = sys.argv[1] if len(sys.argv) > 1 else shutil.which("codex") or APP_CODEX
    if not shutil.which("zstd"):
        raise SystemExit("zstd is needed to pack a transcript")
    lab = Lab(os.path.abspath(codex))
    try:
        scrub(lab, record(lab))
    finally:
        lab.server.shutdown()
        shutil.rmtree(lab.root, ignore_errors=True)
    print(subprocess.run([codex, "--version"], capture_output=True, text=True).stdout.strip(), "->", OUT)


if __name__ == "__main__":
    mcp_server() if sys.argv[1:] == ["--mcp"] else main()
