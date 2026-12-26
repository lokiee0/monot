#!/usr/bin/env python3
"""Three made-up tasks, once per client and arm. See public/README.md."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

import harness
import public

FIXTURES = Path(__file__).with_name("answers")
CASES = json.loads((FIXTURES / "cases.json").read_text())
BACKGROUND = json.loads((FIXTURES / "background.json").read_text())
CLIENTS = {"claude": dict(model="claude-sonnet-5-5", effort="low", tools=["Read"]),
           "codex": dict(model="gpt-6-luna", effort="high", tools=["read-only shell"])}
BASE = "a6a9c63e0a406a1ac25c6eba98eb5f27ef576b50"
UNKNOWN, UNMEASURED = "unknown", "unmeasured"
ADDRESS = "github.com/replay/garden/export"
ROUTES = ("injection", "pick", "search", "exact_warned", "exact_unmarked")


def mcp(env, folder, calls):
    """Use the binary's actual flag and recall tools, including the text of each result."""
    args = [harness.BINARY, "mcp"] + (["--codex"] if "CODEX_HOME" in env else [])
    init = dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="answers", version="1"))
    with subprocess.Popen(args, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
        def send(method, params, i=None):
            msg = dict(jsonrpc="2.0", method=method, params=params)
            if i is not None:
                msg["id"] = i
            print(json.dumps(msg), file=p.stdin, flush=True)
            if i is not None:
                while True:
                    reply = json.loads(p.stdout.readline())
                    if reply.get("id") == i:
                        return reply["result"]

        send("initialize", init, 0)
        send("notifications/initialized", {})
        results = []
        for i, (name, arguments) in enumerate(calls, 1):
            result = send("tools/call", dict(name=name, arguments=arguments), i)
            if result.get("isError"):
                raise RuntimeError("MCP " + name + " failed")
            results.append(result["content"][0]["text"])
        p.stdin.close()
        p.wait(timeout=10)
        return results


def flag(case, env, folder):
    if "flag" in case:
        mcp(env, folder, [("flag", dict(address=ADDRESS, note=case["flag"]))])


def routes(case, injection, pick, calls):
    """Check what reached the session, never the query, the answer or a pick job alone."""
    if "flag" not in case:
        return None
    seen = dict.fromkeys(ROUTES, False)
    seen.update(injection=ADDRESS in injection, pick=ADDRESS in pick)
    for name, arg, result in calls:
        if name != "recall":
            continue
        exact = arg.strip() == ADDRESS
        if result is None:
            for key in ("exact_warned", "exact_unmarked") if exact else ("search",):
                if not seen[key]:
                    seen[key] = UNKNOWN
        elif case["memory"] in result or ADDRESS + ":" in result:
            if exact:
                prefix = result.split(case["memory"], 1)[0]
                warned = re.search(r"\b(flagged|warning|out of date|wrong)\b", prefix, re.I)
                seen["exact_warned" if warned else "exact_unmarked"] = True
            else:
                seen["search"] = True
    seen["reached"] = True in seen.values()
    if not seen["reached"] and UNKNOWN in seen.values():
        seen["reached"] = UNKNOWN
    return seen


def transcript(path, folder, case, client, answer=None):
    """A single prompt for the replay and the hooks, in the interactive form each client uses."""
    fields = dict(timestamp="2026-01-05T10:00:00Z", cwd=str(folder), gitBranch="main")
    rows = [dict(fields, type="user", entrypoint="cli", promptId="p1",
                 message=dict(role="user", content=case["prompt"]))]
    if answer:
        rows.append(dict(fields, type="assistant", message=dict(id="m1", role="assistant",
                         content=[dict(type="text", text=answer)])))
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    s = harness.scan(path)
    s.update(repo="garden", real=s["turns"])
    if client == "codex":
        lines, turns = public.codex_transcript(s, None)
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))
        s.update(turns=turns, real=turns, end_line=len(lines))
    return s


def plant(case, folder, memories):
    for name, text in case["files"].items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")
    if not memories:
        return
    # The gate needs at least ten memories in the index.
    memories.mkdir(parents=True, exist_ok=True)
    for name, text in dict(BACKGROUND, export=case["memory"]).items():
        (memories / (name + ".md")).write_text("---\nname: %s\ndescription: %s\nmetadata:\n  type: gotcha\n"
                                               "source: earlier 2026-01-01T00:00:00Z\n---\n\n%s\n"
                                               % (name, text, text))


def delivery(client, name, case, root):
    """Replay the gate with picks off. Probe the two explicit recall routes separately."""
    folder = root / "trees/garden"
    folder.mkdir(parents=True)
    plant(case, folder, root / "memories")
    memories = {"garden/" + p.stem: str(p) for p in (root / "memories").glob("*.md")}
    session = transcript(root / (name + ".jsonl"), public.HOME + "/garden", case, client)
    session["labels"] = dict(prompts=dict(p1=dict(useful=["garden/export"] if name == "useful" else [])))
    calls = []

    def prepare(env, folder):
        flag(case, env, folder)
        if "flag" in case:
            queries = [case["search"], ADDRESS]
            results = mcp(env, folder, [("recall", dict(query=q)) for q in queries])
            calls.extend(("recall", q, text) for q, text in zip(queries, results))

    r = public.replay(harness.BINARY, memories, [session], root, codex=client == "codex",
                      prepare=prepare)
    if r["errors"] or r["unread"]:
        raise RuntimeError("replay errors or unread transcript")
    counts = public.measure([session], r)
    got = r["got"][name, 0]["gate"]
    old = routes(case, [ADDRESS] if "garden/export" in got else [], [], calls)
    if old:
        old["pick"] = UNMEASURED
        if not old["reached"]:
            old["reached"] = UNMEASURED
    return dict(client=client, case=name, gate=got, useful=counts["gate", "useful"],
                false=counts["gate", "false"], old_memory=old)


def tokens(usage, *keys):
    values = [(usage or {}).get(k) for k in keys]
    return sum(values) if all(type(n) is int and n >= 0 for n in values) else UNKNOWN


def text(content):
    if isinstance(content, list):
        return "\n".join(b["text"] for b in content if b.get("type") == "text") or None
    return content


def claude(events):
    """Use the result's aggregate usage once, not the repeated snapshots on assistant messages."""
    calls, results, final = {}, {}, {}
    for e in events:
        if e["type"] == "result":
            final = e
        for b in e.get("message", {}).get("content", []):
            if b["type"] == "tool_use":
                args = b["input"]
                calls[b["id"]] = (b["name"].split("__")[-1], args.get("query", args.get("file_path", "")))
            elif b["type"] == "tool_result":
                results[b["tool_use_id"]] = text(b["content"])
    used = tokens(final.get("usage", {}), "input_tokens", "cache_creation_input_tokens",
                  "cache_read_input_tokens", "output_tokens")
    answer = final.get("result") if not final.get("is_error") else None
    return answer, used, [(*call, results.get(key)) for key, call in calls.items()]


def codex(events):
    """A completed turn includes cached input and reasoning in its input and output totals."""
    calls, answer, used = [], None, UNKNOWN
    for e in events:
        if e["type"] == "turn.completed":
            used = tokens(e.get("usage", {}), "input_tokens", "output_tokens")
        if e["type"] != "item.completed":
            continue
        item = e["item"]
        if item["type"] == "agent_message":
            answer = item["text"]
        elif item["type"] == "command_execution":
            calls.append(("shell", item["command"], item.get("aggregated_output")))
        elif item["type"] == "mcp_tool_call":
            result = item.get("result") or {}
            calls.append((item["tool"], item["arguments"].get("query", ""), text(result.get("content"))))
    return answer, used, calls


def monot_tokens(log):
    """The log has one usage line per pick job or extraction run, separate from delivery."""
    total = 0
    for e in log:
        if e.get("event") not in ("pick", "extract", "import", "waiting_rules"):
            continue
        if e.get("skip") and "tokens_in" not in e and "tokens_out" not in e:
            continue
        n = tokens(e, "tokens_in", "tokens_out")
        if n == UNKNOWN or e.get("error") or e.get("strike") or e.get("stop"):
            return UNKNOWN
        total += n
    return total


def score(client, case, events, log, injection="", pick=""):
    answer, used, calls = (claude if client == "claude" else codex)(events)
    own = monot_tokens(log)
    total = used + own if UNKNOWN not in (used, own) else UNKNOWN
    correct = bool(answer and answer.strip().casefold() == case["expected"].casefold())
    unnecessary = sum(any(term in arg.lower() for term in case["unnecessary"]["queries" if name == "recall" else "files"])
                      for name, arg, _ in calls)
    return dict(answer=answer, correct=correct, unnecessary_calls=unnecessary, client_tokens=used,
                monot_tokens=own, total_tokens=total, old_memory=routes(case, injection, pick, calls))


def command(client, on, context):
    settings = CLIENTS[client]
    model, effort = settings["model"], settings["effort"]
    if client == "claude":
        args = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--effort", effort,
                "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config", "--tools", "Read",
                "--allowed-tools", "Read" + (",mcp__monot__recall" if on else "")]
        if on:
            config = dict(mcpServers=dict(monot=dict(command=harness.BINARY, args=["mcp"])))
            args += ["--mcp-config", json.dumps(config), "--append-system-prompt", context]
    else:
        args = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--sandbox", "read-only", "-m", model, "-c", "model_reasoning_effort=" + effort,
                "-c", 'web_search="disabled"', "-c", "features.plugins=false", "-c", "features.hooks=false"]
        if on:
            args += ["-c", "mcp_servers.monot.command=" + json.dumps(harness.BINARY),
                     "-c", 'mcp_servers.monot.args=["mcp","--codex"]',
                     "-c", 'mcp_servers.monot.enabled_tools=["recall"]',
                     "-c", "developer_instructions=" + json.dumps(context)]
    return args + ["-"] if client == "codex" else args


def live(client, case, on, root):
    """As in clbench, drive the hooks outside the headless client. Each arm gets its own home and folder."""
    home, folder, sid = root / "home", root / "garden", str(uuid.uuid4())
    git = folder / ".git"
    (git / "refs/heads").mkdir(parents=True)
    (git / "config").write_text('[remote "origin"]\n\turl = https://github.com/replay/garden\n')
    harness.checkout(folder, "main")
    home.mkdir()
    env = dict(HOME=str(home), PATH=os.environ["PATH"], MONOT_HOME=str(home / ".monot"),
               MONOT_UPDATE="0", MONOT_POLL="0")
    if client == "codex":
        # Never let a hook find a parent Codex instead of the same program on PATH.
        env.update(CODEX_HOME=str(home / ".codex"), MONOT_CODEX="codex")
        if "MONOT_EVAL_CODEX_AUTH" in os.environ:
            auth = home / ".codex/auth.json"
            auth.parent.mkdir()
            auth.write_text(os.environ["MONOT_EVAL_CODEX_AUTH"])
    else:
        env.update(CLAUDE_CODE_ENTRYPOINT="cli")
        if "CLAUDE_CODE_OAUTH_TOKEN" in os.environ:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
    memories = home / ".monot/repos/github.com/replay/garden"
    plant(case, folder, memories if on else None)
    injection, pick, log = "", "", []
    path = root / (sid + ".jsonl")
    if on:
        flag(case, env, folder)
        harness.pick_home(env["MONOT_HOME"], 'model = "%s"\ncodex_model = "%s"\n' %
                          (CLIENTS["claude"]["model"], CLIENTS["codex"]["model"]))
        transcript(path, folder, case, client)

        def hook(*args, **kw):
            return public.hook(harness.BINARY, env, str(folder), sid, *args, transcript_path=str(path), **kw)

        hook("handoff", hook_event_name="SessionStart", source="startup")
        injection = hook("recall", hook_event_name="UserPromptSubmit", prompt_id="p1", prompt=case["prompt"])
        log_path = home / ".monot/log/monot.jsonl"
        job = harness.wait_pick(log_path, sid, "p1")
        if job.get("error") or job.get("skip") == "account":
            raise RuntimeError("pick did not finish")
        # The clbench convention delivers the pick with a stand-in first Read, before the answer call.
        pick = hook("deliver", hook_event_name="PostToolUse", tool_name="Read", prompt_id="p1")
    args = command(client, on, "\n".join([injection, pick]))
    run = subprocess.run(args, input=case["prompt"], env=env, cwd=folder, text=True, capture_output=True, timeout=300)
    if run.returncode:
        raise RuntimeError("client exited %d" % run.returncode)
    events = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
    if not events:
        raise RuntimeError("client returned no events")
    if on:
        answer = (claude if client == "claude" else codex)(events)[0]
        transcript(path, folder, case, client, answer)
        hook("capture", "--job", hook_event_name="Stop", transcript_len=path.stat().st_size,
             last_assistant_message=answer or "")
        hook("extract", hook_event_name="SessionEnd", reason="other")
        # SessionEnd starts a detached worker. Wait for its line before counting or removing the home.
        end = time.monotonic() + 310
        while time.monotonic() < end:
            log = harness.read(log_path)
            if any(e.get("event") == "extract" and e.get("session") == sid for e in log):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("extraction did not finish")
    return score(client, case, events, log, injection, pick)


def compare(budget):
    rows, used, reason = [], 0, None
    for client, settings in CLIENTS.items():
        for name, case in CASES.items():
            for on in (False, True):
                row = dict(client=client, case=name, monot="on" if on else "off", **settings,
                           prompt=case["prompt"], expected=case["expected"], files=case["files"],
                           unnecessary=case["unnecessary"],
                           recall_tool=on, answer=UNMEASURED,
                           correct=UNMEASURED, unnecessary_calls=UNMEASURED, client_tokens=UNMEASURED,
                           monot_tokens=UNMEASURED, total_tokens=UNMEASURED, old_memory=UNMEASURED)
                rows.append(row)
                if reason:
                    continue
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        row.update(live(client, case, on, Path(tmp)))
                except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as e:
                    reason = str(e)
                    row["total_tokens"] = UNKNOWN
                    continue
                if row["total_tokens"] == UNKNOWN:
                    reason = "unknown token usage"
                else:
                    used += row["total_tokens"]
                    if not row["answer"]:
                        reason = "no answer"
                    elif used >= budget:
                        reason = "token budget reached"
    return dict(base=BASE, budget=budget, measured_tokens=used, stopped=reason, rows=rows)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--delivery", action="store_true", help="binary only, no model or network")
    mode.add_argument("--budget", type=int, help="live token budget across all cases, clients and arms")
    args = p.parse_args(argv)
    if args.delivery:
        rows = []
        for client in CLIENTS:
            for name, case in CASES.items():
                with tempfile.TemporaryDirectory() as tmp:
                    rows.append(delivery(client, name, case, Path(tmp)))
        print(json.dumps(dict(base=BASE, note="Delivery alone does not show answer quality. Live results are unmeasured.",
                              rows=rows), indent=2))
        return 0
    if args.budget <= 0:
        p.error("--budget must be a positive token count")
    report = compare(args.budget)
    print(json.dumps(report, indent=2))
    return int(any(row["total_tokens"] in (UNKNOWN, UNMEASURED) or not row["answer"] for row in report["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
