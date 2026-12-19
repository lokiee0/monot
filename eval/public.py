#!/usr/bin/env python3
"""The public eval set (eval/public/) replayed through the monot binary the way a default install behaves: the gate,
the picks and the habit list.

    python3 eval/public.py [--binary PATH] [--json OUT] [--no-picks]

Prints precision, false injections, carry-over and the recall hook's latency as a Markdown table, each with its count,
for the gate alone and for the default install; --json also writes them as one JSON object. A pick needs a model, so
the run calls the `claude` of this machine through the Plan provider. --no-picks replays the gate alone, with no model
call and no network. When a pick job fails, times out or is missing, the first line says how many, the exit code is 1
and --json writes no file. eval/public/README.md says what the set holds and gives each number's numerator and
denominator.
"""
import argparse
import glob
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter

import harness

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SET = os.path.join(REPO, "eval", "public")
HOME = "/made-up/home"
GATE_ALONE = "extract = false\npick = false\n"
NO_LOGIN = "picks need a `claude` that is logged in, and %s. Run with --no-picks to replay the gate alone, with no model call."
ORIGINS = ("gate", "pick")


def load(root=SET):
    """The set, found by walking `root`: each memory file under memories/ by its address there, and each transcript
    of sessions/<repo>/ with the labels of the `.labels.json` beside it, oldest first."""
    top = os.path.join(root, "memories")
    memories = {os.path.relpath(os.path.join(d, f), top)[:-3]: os.path.join(d, f)
                for d, _, files in os.walk(top) for f in files if f.endswith(".md")}
    sessions = []
    for path in glob.glob(os.path.join(root, "sessions", "*", "*.jsonl")):
        s = harness.scan(path)
        s["repo"] = os.path.basename(os.path.dirname(path))
        s["real"] = [t for t in s["turns"] if t["real"]]
        with open(path[:-6] + ".labels.json") as fh:
            s["labels"] = json.load(fh)
        sessions.append(s)
    named = {a for s in sessions for label in s["labels"]["prompts"].values()
             for a in label["useful"] + label.get("near_miss", [])}
    if named - set(memories):
        sys.exit("labels name memories that the set does not hold: %s" % ", ".join(sorted(named - set(memories))))
    return memories, sorted(sessions, key=lambda s: s["first"])


def scope_of(address):
    """The repo whose sessions can recall the memory at a set address, None for a global memory."""
    parts = address.split("/")
    return None if parts[0] == "global" else parts[1] if parts[0] == "builtin" else parts[0]


def scratch_dir():
    """The folder for the scratch world: the first folder outside the home that the binary can work in, else target/
    of this checkout. A pick request holds the world's path, in the tool calls of the session, and a folder outside
    the home names nobody. The binary drops every path that holds /tmp/ as noise (turn::norm_path), so a world there
    would lose the absolute paths of its transcripts; the world also needs a folder where a script can run, for the
    `claude` of `plan_home`."""
    home = os.path.expanduser("~") + "/"
    fits = lambda tmp: (harness.norm_path(os.path.join(tmp, "a.py"), "") is not None and os.access(tmp, os.W_OK)
                        and not os.statvfs(tmp).f_flag & getattr(os, "ST_NOEXEC", 0))
    for tmp in (tempfile.gettempdir(), os.environ.get("XDG_RUNTIME_DIR"), "/dev/shm"):
        tmp = os.path.realpath(tmp) if tmp else ""
        if os.path.isdir(tmp) and not (tmp + "/").startswith(home) and fits(tmp):
            return tmp
    tmp = os.path.join(REPO, "target")
    os.makedirs(tmp, exist_ok=True)
    if fits(tmp):
        return tmp
    sys.exit("the binary reads %s as noise, so the replay cannot run there: move the checkout" % tmp)


def lines_in(path):
    try:
        with open(path, "rb") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def hook(binary, env, folder, sid, *args, **payload):
    """One hook of plugin/hooks/hooks.json through the binary, as Claude Code calls it for session `sid` in `folder`.
    Returns the text that the hook adds to Claude's context."""
    out = subprocess.run((binary,) + args, input=json.dumps(dict(payload, session_id=sid, cwd=folder)).encode(),
                         env=dict(env, CLAUDE_PROJECT_DIR=folder), capture_output=True).stdout
    return json.loads(out).get("hookSpecificOutput", {}).get("additionalContext", "") if out.strip() else ""


def plan_home(binary, env, real_home):
    """Makes the scratch home of `env` a default install that can reach the Plan provider. Its extract.toml is the one
    that the binary writes at a session start in a home without one, plus `extract = false`, because the set's memories
    stand in for extraction. It gets the login of this machine's `claude` (`harness.plan_env`), and a `claude` first on
    PATH that notes the model of each call and then runs the real one. Returns the file of those notes. Stops the run
    when `claude` is missing or not logged in."""
    toml = os.path.join(env["MONOT_HOME"], "extract.toml")
    os.remove(toml)
    hook(binary, env, env["HOME"], "settings", "handoff", hook_event_name="SessionStart", source="startup")
    with open(toml, "a") as fh:
        fh.write("extract = false\n")
    with open(toml) as fh:
        settings = fh.read()
    claude = shutil.which("claude")
    if not claude:
        sys.exit(NO_LOGIN % "PATH has no `claude`")
    made_up, harness.HOME = harness.HOME, real_home
    try:
        env.update(harness.plan_env(env, settings))
    finally:
        harness.HOME = made_up
    calls, shim = os.path.join(env["HOME"], "claude-models"), os.path.join(env["HOME"], "bin", "claude")
    os.makedirs(os.path.dirname(shim))
    with open(shim, "w") as fh:
        fh.write('#!/bin/sh\nprev=\nfor a in "$@"; do\n  [ "$prev" = --model ] && echo "$a" >> %s\n  prev=$a\ndone\n'
                 'exec %s "$@"\n' % (shlex.quote(calls), shlex.quote(claude)))
    os.chmod(shim, 0o755)
    env["PATH"] = os.path.dirname(shim) + ":" + env["PATH"]
    if subprocess.run([shim, "auth", "status"], env=env, stdin=subprocess.DEVNULL, capture_output=True).returncode:
        sys.exit(NO_LOGIN % "`claude auth status` says that this one is not")
    return calls


def replay(binary, memories, sessions, root=SET, picks=False):
    """Every session through `harness.replay`, in time order, in one scratch home with no update check and no
    extraction. A memory is in the home from its `source` date on, and one without a date from the start, at the
    address the binary gives it there. Each stand-in folder holds the files of trees/<repo>/, so the rot check has a
    tree to read.

    Without `picks` the home has picks off, and the replay is the gate alone. With `picks` the home is a default
    install (`plan_home`), and the replay also runs the other hooks that put a memory into a session: `habits` at each
    session start, and `deliver` once in each turn that has a tool call, after the turn's pick job has ended. The
    prompt hook starts a pick job for every prompt that it searches for, a short one too (pick::start). A turn with no
    tool call gets no `deliver`, so its pick is dropped, as in a live session.

    Returns `got`, the set addresses that reached Claude on each prompt by (session, turn) and by origin (gate, pick);
    `habits`, the habit list of each session; the handoff record `pushes` that `harness.replay` read; `pushed`, the
    sessions with a push in the binary's log; the recall `timings` in ms; the binary's `errors`; and `jobs`, what the
    pick jobs did (`pick_jobs`)."""
    dated = {a: harness.fact_date(p) for a, p in memories.items()}
    real_home = harness.HOME
    marks, back, planted, habits, notes, waits = {}, {}, set(), {}, [], {}

    def before(env, folder, at, kind, s, i):
        orhome, sid = env["MONOT_HOME"], s["sid"]
        log = os.path.join(orhome, "log", "monot.jsonl")
        if "MONOT_UPDATE" not in env:
            env["MONOT_UPDATE"] = "0"
            os.makedirs(orhome, exist_ok=True)
            if picks:
                notes.append(plan_home(binary, env, real_home))
            else:
                with open(os.path.join(orhome, "extract.toml"), "w") as fh:
                    fh.write(GATE_ALONE)
        tree = os.path.join(root, "trees", s["repo"])
        if folder not in planted and os.path.isdir(tree):
            shutil.copytree(tree, folder, dirs_exist_ok=True)
        planted.add(folder)
        for address, src in memories.items():
            if scope_of(address) not in (None, s["repo"]) or (dated[address] and dated[address] > at):
                continue
            scope, name = address.split("/")[0], address.rsplit("/", 1)[1]
            real = address if scope in ("builtin", "global") else "%s/%s" % (harness.identity(folder)[1], name)
            dst = os.path.join(env["HOME"], harness.home_path(real, folder))
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
            back["builtin/%s/%s" % (harness.slug(folder), name) if scope == "builtin" else real] = address
        if kind == 0 and picks:
            listed = hook(binary, env, folder, sid, "habits", hook_event_name="SessionStart", source="startup")
            habits[sid] = [back[a] for a in re.findall(r"^- (\S+): ", listed, re.M)]
        if kind == 1:
            marks[sid, i] = lines_in(log)
        if kind == 2 and picks:
            said = [e for e in harness.read(log)[marks[sid, i]:] if e.get("session") == sid] if os.path.exists(log) else []
            if any(e.get("event") == "recall" for e in said) and not any(e.get("reason") == "empty-args" for e in said):
                waits[sid, "t%d" % i] = harness.wait_pick(log, sid, "t%d" % i)
                if s["turns"][i].get("tool_at"):
                    hook(binary, env, folder, sid, "deliver", hook_event_name="PostToolUse", prompt_id="t%d" % i)
            elif not said and s["turns"][i]["real"]:
                waits[sid, "t%d" % i] = None
        if notes and os.path.exists(notes[0]):
            with open(notes[0]) as fh:
                notes[1:] = fh.read().split()

    keep = harness.HOME, tempfile.tempdir
    harness.HOME, tempfile.tempdir = HOME, scratch_dir()
    try:
        pushes, timings, events, _ = harness.replay(binary, sessions, picks=picks, before=before)
    finally:
        harness.HOME, tempfile.tempdir = keep
    got, order = {}, sorted(marks.items(), key=lambda mark: mark[1])
    for k, ((sid, i), start) in enumerate(order):
        end = order[k + 1][1] if k + 1 < len(order) else len(events)
        recall = next((e for e in events[start:end] if e.get("event") == "recall" and e.get("session") == sid), {})
        scored = {c["address"] for c in recall.get("candidates", [])}
        got[sid, i] = dict(gate=[back[a] for a in recall.get("injected", []) if a in scored], pick=[])
    for e in events:
        if e.get("event") == "deliver":
            got[e["session"], int(e["prompt_id"][1:])]["pick"].append(back[e["memory"]])
    return dict(got=got, habits=habits, pushes=pushes, pushed={e.get("session") for e in events if e.get("event") == "pushed"},
                timings=timings, errors=[e.get("error", "") for e in events if e.get("event") == "error"],
                jobs=pick_jobs(sessions, events, notes[1:], waits) if picks else None)


def pick_jobs(sessions, events, models, waits):
    """What the pick jobs of a replay did, from the binary's log: how many ran, the `models` that the Plan provider was
    asked for (one per call of `claude`), the tokens, and where each job ended. A job ends with no memory chosen, with
    its memory delivered, or with its memory dropped: by the job (`own`, `rot`, `echo` and the like), by the tool hook
    because the session ledger holds it (`ledger`), or because its turn has no tool call.

    `waits` holds what the replay got when it waited for the job of each case, and `errors` counts the jobs that did
    not end cleanly, by kind: `failed` when the job logged an error, `timed_out` when it logged nothing in
    `harness.PICK_WAIT` seconds, and `missing` when the prompt hook logged nothing, so no job began. A job's error
    text can hold a path, so it goes to stderr and not into the result."""
    jobs = [e for e in events if e.get("event") == "pick"]
    with_tool = {(s["sid"], "t%d" % i) for s in sessions for i, t in enumerate(s["turns"]) if t.get("tool_at")}
    ready = [j for j in jobs if j.get("memory") and not j.get("skip")]
    dropped = Counter(j["skip"] for j in jobs if j.get("skip") not in (None, "error"))
    dropped.update(e.get("reason") for e in events if e.get("event") == "pick_drop")
    dropped["no_tool_call"] += sum((j["session"], j["prompt_id"]) not in with_tool for j in ready)
    errors = Counter()
    for (sid, prompt), line in sorted(waits.items()):
        kind = ("missing" if line is None else "timed_out" if "prompt_id" not in line
                else "failed" if line.get("skip") == "error" else None)
        if kind:
            errors[kind] += 1
            print("pick job %s %s %s: %s" % (sid, prompt, kind, (line or {}).get("error", "no log line")), file=sys.stderr)
    return dict(jobs=len(jobs), model_calls=len(models), model=", ".join(sorted(set(models))),
                tokens_in=sum(j.get("tokens_in", 0) for j in jobs), tokens_out=sum(j.get("tokens_out", 0) for j in jobs),
                delivered=sum(e.get("event") == "deliver" for e in events),
                chose_none=sum(not j.get("memory") and not j.get("skip") for j in jobs),
                dropped={k: n for k, n in sorted(dropped.items()) if n}, errors=dict(sorted(errors.items())))


def measure(sessions, r):
    """The counts behind each number of the replay `r`. A case's label names the memories that are useful for it; every
    other memory that reaches Claude on it is not, and each one that reaches a case with no useful memory is a false
    injection, as in `harness.gate_metrics`. What reaches Claude on a case is counted by origin: the gate's injections
    and the delivered pick. A useful memory is delivered on a case when the habit list of the session, or the gate or
    a pick on that case or an earlier one, put it into the session. A handoff pair's label names the identifiers that
    the later session should receive, and a pair with none is a later session on another task. An identifier is
    carried when a handoff record pushed by the later session's third real prompt holds it, by `harness.present`."""
    m = Counter()
    by_sid = {s["sid"]: s for s in sessions}
    for s in sessions:
        held = set(r["habits"].get(s["sid"], ()))
        m["habit_lines"] += len(held)
        for i, t in enumerate(s["turns"]):
            if not t["real"]:
                continue
            label = s["labels"]["prompts"][t["prompt_id"]]
            useful, near, reached = set(label["useful"]), set(label.get("near_miss", [])), set()
            for origin in ORIGINS:
                from_origin = set(r["got"][s["sid"], i][origin])
                reached |= from_origin
                m[origin, "injections"] += len(from_origin)
                m[origin, "useful"] += len(from_origin & useful)
                m[origin, "false"] += 0 if useful else len(from_origin)
                m[origin, "near_miss"] += len(from_origin & near)
            held |= reached
            m["prompts"] += 1
            m["useful"] += len(useful)
            m["not_delivered"] += len(useful - held)
            m["nothing"] += not useful
            m["false_cases"] += bool(reached) and not useful
            m["near_miss_prompts"] += bool(near)
            m["near_misses"] += len(near)
        pair = s["labels"].get("handoff")
        if not pair:
            continue
        wanted = [(c, i) for c in harness.CLASSES for i in pair["receives"].get(c, [])]
        folders = [s["cwd"], by_sid[pair["earlier"]]["cwd"]]
        early = "\n".join(x["text"] for x in r["pushes"].get(s["sid"], []) if x["prompt"] <= 3)
        carried = harness.found_in(early, set(folders), folders)
        m["pairs"] += 1
        m["identifiers"] += len(wanted)
        m["carried"] += sum(harness.present(c, i, carried) for c, i in wanted)
        m["other_task"] += not wanted
        m["other_task_pushed"] += not wanted and s["sid"] in r["pushed"]
    return m


def view(m, r):
    """One replay's numbers, each with its numerator and denominator, and by origin where a pick can add to it."""
    part = lambda n, d: dict(numerator=n, denominator=d)
    total = lambda key: sum(m[o, key] for o in ORIGINS)
    return dict(
        precision=dict(part(total("useful"), total("injections")),
                       **{o: part(m[o, "useful"], m[o, "injections"]) for o in ORIGINS}),
        false_injections=dict(part(total("false"), total("injections")), **{o: m[o, "false"] for o in ORIGINS}),
        nothing_cases_injected=part(m["false_cases"], m["nothing"]),
        near_miss_injections=dict(part(total("near_miss"), m["near_misses"]), **{o: m[o, "near_miss"] for o in ORIGINS}),
        useful_not_delivered=part(m["not_delivered"], m["useful"]),
        deliveries=dict(gate=m["gate", "injections"], pick=m["pick", "injections"], habit_list=m["habit_lines"]),
        carry_over=part(m["carried"], m["identifiers"]),
        other_task_pushes=part(m["other_task_pushed"], m["other_task"]),
        latency=dict(p50_ms=round(harness.pct(r["timings"], 0.5), 1), p95_ms=round(harness.pct(r["timings"], 0.95), 1),
                     prompts=len(r["timings"])),
        binary_errors=len(r["errors"]))


def numbers(version, memories, sessions, gate, default=None, seconds=None):
    """The object that --json writes: the binary's version, the UTC date and the platform of the run, the set's counts,
    whether picks ran and with which model, and the numbers of the two replays: `gate` for the gate alone, `default`
    for the default install."""
    m = measure(sessions, gate)
    return dict(
        version=version, date=time.strftime("%Y-%m-%d", time.gmtime()),
        platform="%s %s" % (platform.system(), platform.machine()),
        set=dict(repos=len({s["repo"] for s in sessions}), sessions=len(sessions), memories=len(memories),
                 cases=m["prompts"], nothing_cases=m["nothing"], near_miss_cases=m["near_miss_prompts"],
                 handoff_pairs=m["pairs"], other_task_pairs=m["other_task"]),
        picks=dict(default["jobs"], ran=True, seconds=seconds) if default else dict(ran=False),
        gate_alone=view(m, gate),
        default_install=view(measure(sessions, default), default) if default else None)


def unclean(n):
    """How many pick jobs of the run did not end cleanly."""
    return sum(n["picks"].get("errors", {}).values())


def table(n):
    """The numbers as a Markdown table. When a pick job did not end cleanly, the first line says how many."""
    share = lambda x: "%.0f%%, " % (100.0 * x["numerator"] / x["denominator"]) if x["denominator"] else ""
    count = lambda x: "%s%d of %d" % (share(x), x["numerator"], x["denominator"])
    split = lambda x, routes: " (%s)" % ", ".join(
        "%s %s" % (o, "%d of %d" % (x[o]["numerator"], x[o]["denominator"]) if isinstance(x[o], dict) else x[o])
        for o in ORIGINS) if len(routes) > 1 else ""
    cells = lambda v, routes: {
        "Precision": count(v["precision"]) + split(v["precision"], routes),
        "False injections": "%s%s; %d of %d such cases" % (
            count(v["false_injections"]), split(v["false_injections"], routes),
            v["nothing_cases_injected"]["numerator"], v["nothing_cases_injected"]["denominator"]),
        "Near-miss injections": count(v["near_miss_injections"]) + split(v["near_miss_injections"], routes),
        "Useful memories not delivered": count(v["useful_not_delivered"]),
        "Deliveries by route": ", ".join("%s %d" % (k.replace("_", " "), v["deliveries"][k]) for k in routes),
        "Carry-over": count(v["carry_over"]),
        "Pushes to another task": count(v["other_task_pushes"]),
        "Recall hook latency": "p50 %.1f ms, p95 %.1f ms, %d prompts" % (
            v["latency"]["p50_ms"], v["latency"]["p95_ms"], v["latency"]["prompts"]),
        "Binary errors": str(v["binary_errors"]),
    }
    what = {
        "Precision": "memories that reached Claude at a prompt and are labeled useful for the case, of all that reached it",
        "False injections": "memories that reached a case labeled \"nothing should be injected\", of all that reached Claude",
        "Near-miss injections": "near-miss memories that reached their case, of all near-miss labels",
        "Useful memories not delivered": "useful labels whose memory no route put into the session at or before the case",
        "Deliveries by route": "gate injections, delivered picks and habit list lines",
        "Carry-over": "labeled identifiers in a handoff record pushed by the later session's third real prompt",
        "Pushes to another task": "later sessions on another task that got a handoff record",
        "Recall hook latency": "run time of `monot recall`, process start included",
        "Binary errors": "error lines in the binary's log",
    }
    gate, p = cells(n["gate_alone"], ("gate",)), n["picks"]
    default = cells(n["default_install"], ("gate", "pick", "habit_list")) if n["default_install"] else dict.fromkeys(gate, "not run")
    s = n["set"]
    listed = lambda counts: ", ".join("%s %d" % kv for kv in counts.items()) or "none"
    picks = "Picks did not run (--no-picks), so the default install has no numbers." if not p["ran"] else (
        "Picks ran through %s in %d s: %d jobs, %d model calls, tokens %d in and %d out; %d delivered, %d chose no memory, "
        "dropped: %s; errors: %s. A model chooses the picks, so the default install's counts can differ between two runs."
        % (p["model"] or "no model", p["seconds"], p["jobs"], p["model_calls"], p["tokens_in"], p["tokens_out"], p["delivered"],
           p["chose_none"], listed(p["dropped"]), listed(p["errors"])))
    bad = ["FAILED RUN: %d pick job%s did not end cleanly (%s), so the default install's numbers are not a result."
           % (unclean(n), "" if unclean(n) == 1 else "s", listed(p["errors"])), ""] if unclean(n) else []
    return "\n".join(bad + [
        "Monot %s on the public eval set, run on %s (UTC) on %s, %s."
        % (n["version"], n["date"], n["platform"], "picks by %s" % p["model"] if p["ran"] else "no picks"),
        "", "The set: %d repos, %d sessions, %d memories, %d cases, %d handoff pairs."
        % (s["repos"], s["sessions"], s["memories"], s["cases"], s["handoff_pairs"]),
        "", "| Number | Gate alone | Default install: gate, picks and habit list | What is counted |", "|---|---|---|---|"]
        + ["| %s | %s | %s | %s |" % (k, gate[k], default[k], what[k]) for k in gate] + ["", picks])


def main(argv=None, root=SET):
    p = argparse.ArgumentParser(description="Replays the public eval set through the monot binary.")
    p.add_argument("--binary", default=harness.BINARY, help="the monot binary (default: target/release/monot)")
    p.add_argument("--json", metavar="OUT", help="also write the numbers to OUT as one JSON object")
    p.add_argument("--no-picks", action="store_true", help="replay the gate alone: no model call and no network")
    args = p.parse_args(argv)
    binary = os.path.abspath(args.binary)
    if not os.path.isfile(binary):
        sys.exit('no binary at %s; run cargo build --release --locked, or pass an installed one: --binary "$(command -v monot)"' % binary)
    version = subprocess.run([binary, "version"], capture_output=True, text=True).stdout.strip()
    memories, sessions = load(root)
    default, began = None, time.time()
    if not args.no_picks:
        default = replay(binary, memories, sessions, root, picks=True)
    seconds = round(time.time() - began)
    n = numbers(version, memories, sessions, replay(binary, memories, sessions, root), default, seconds)
    print(table(n))
    if unclean(n):
        sys.exit("%d pick job(s) did not end cleanly%s" % (unclean(n), "; wrote no file to %s" % args.json if args.json else ""))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(n, fh, indent=2)
            fh.write("\n")


if __name__ == "__main__":
    main()
