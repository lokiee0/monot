#!/usr/bin/env python3
"""The public eval set (eval/public/) replayed through the monot binary, with no model call and no network.

    python3 eval/public.py [--binary PATH] [--json OUT]

Prints precision, false injections, carry-over and the recall hook's latency as a Markdown table, each with its count;
--json also writes them as one JSON object. eval/public/README.md says what the set holds and gives each number's
numerator and denominator.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

import harness

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SET = os.path.join(REPO, "eval", "public")
HOME = "/made-up/home"
OFFLINE = "extract = false\npick = false\n"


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
    """The folder for the scratch world: target/ of this checkout. The binary drops a path under /tmp/ as noise
    (turn::norm_path), so a world there would lose the absolute paths of its transcripts."""
    tmp = os.path.join(REPO, "target")
    if harness.norm_path(os.path.join(tmp, "a.py"), "") is None:
        sys.exit("the binary reads %s as noise, so the replay cannot run there: move the checkout" % tmp)
    os.makedirs(tmp, exist_ok=True)
    return tmp


def lines_in(path):
    try:
        with open(path, "rb") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


def replay(binary, memories, sessions, root=SET):
    """Every session through `harness.replay`, in time order, in one scratch home that stays offline: no update check,
    no extraction, no pick. A memory is in the home from its `source` date on, and one without a date from the start,
    at the address the binary gives it there. Each stand-in folder holds the files of trees/<repo>/, so the rot check
    has a tree to read. Returns the memories that the gate injected on each prompt, by (session, turn) and as set
    addresses, then the handoff record pushes that `harness.replay` read, the sessions with a push in the binary's log,
    the recall timings in ms and the binary's errors."""
    dated = {a: harness.fact_date(p) for a, p in memories.items()}
    marks, back, planted = [], {}, set()

    def before(env, folder, at, kind, s, i):
        orhome = env["MONOT_HOME"]
        if "MONOT_UPDATE" not in env:
            env["MONOT_UPDATE"] = "0"
            os.makedirs(orhome, exist_ok=True)
            with open(os.path.join(orhome, "extract.toml"), "w") as fh:
                fh.write(OFFLINE)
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
        if kind == 1:
            marks.append((s["sid"], i, lines_in(os.path.join(orhome, "log", "monot.jsonl"))))

    keep = harness.HOME, tempfile.tempdir
    harness.HOME, tempfile.tempdir = HOME, scratch_dir()
    try:
        pushes, timings, events, _ = harness.replay(binary, sessions, before=before)
    finally:
        harness.HOME, tempfile.tempdir = keep
    got = {}
    for k, (sid, i, start) in enumerate(marks):
        end = marks[k + 1][2] if k + 1 < len(marks) else len(events)
        recall = next((e for e in events[start:end] if e.get("event") == "recall" and e.get("session") == sid), {})
        scored = {c["address"] for c in recall.get("candidates", [])}
        got[sid, i] = [back[a] for a in recall.get("injected", []) if a in scored]
    pushed = {e.get("session") for e in events if e.get("event") == "pushed"}
    return got, pushes, pushed, timings, [e.get("error", "") for e in events if e.get("event") == "error"]


def measure(sessions, got, pushes, pushed):
    """The counts behind each number. A case's label names the memories that are useful for it; every other injection
    on it is not, and each injection on a case with no useful memory is a false injection, as in
    `harness.gate_metrics`. A useful memory that an earlier case of the session got is not due again, because the
    session ledger holds it. A handoff pair's label names the identifiers that the later session should receive, and a
    pair with none is a later session on another task. An identifier is carried when a handoff record pushed by the
    later session's third real prompt holds it, by `harness.present`."""
    m = Counter()
    by_sid = {s["sid"]: s for s in sessions}
    for s in sessions:
        held = set()
        for i, t in enumerate(s["turns"]):
            if not t["real"]:
                continue
            label = s["labels"]["prompts"][t["prompt_id"]]
            useful, near, injected = set(label["useful"]), set(label.get("near_miss", [])), set(got[s["sid"], i])
            m["prompts"] += 1
            m["injections"] += len(injected)
            m["useful_injections"] += len(injected & useful)
            m["useful"] += len(useful - held)
            m["misses"] += len(useful - held - injected)
            held |= injected
            m["nothing"] += not useful
            m["false"] += 0 if useful else len(injected)
            m["false_cases"] += bool(injected) and not useful
            m["near_miss_prompts"] += bool(near)
            m["near_misses"] += len(near)
            m["near_miss_injections"] += len(injected & near)
        pair = s["labels"].get("handoff")
        if not pair:
            continue
        wanted = [(c, i) for c in harness.CLASSES for i in pair["receives"].get(c, [])]
        folders = [s["cwd"], by_sid[pair["earlier"]]["cwd"]]
        early = "\n".join(x["text"] for x in pushes.get(s["sid"], []) if x["prompt"] <= 3)
        carried = harness.found_in(early, set(folders), folders)
        m["pairs"] += 1
        m["identifiers"] += len(wanted)
        m["carried"] += sum(harness.present(c, i, carried) for c, i in wanted)
        m["other_task"] += not wanted
        m["other_task_pushed"] += not wanted and s["sid"] in pushed
    return m


def numbers(version, memories, sessions, m, timings, errors):
    """The object that --json writes: the binary's version, the set's counts, and each number's numerator and
    denominator."""
    part = lambda k, n: dict(numerator=m[k], denominator=m[n])
    return dict(
        version=version,
        set=dict(repos=len({s["repo"] for s in sessions}), sessions=len(sessions), memories=len(memories),
                 cases=m["prompts"], nothing_cases=m["nothing"], near_miss_cases=m["near_miss_prompts"],
                 handoff_pairs=m["pairs"], other_task_pairs=m["other_task"]),
        precision=part("useful_injections", "injections"),
        false_injections=part("false", "injections"),
        nothing_cases_injected=part("false_cases", "nothing"),
        useful_not_injected=part("misses", "useful"),
        near_miss_injections=part("near_miss_injections", "near_misses"),
        carry_over=part("carried", "identifiers"),
        other_task_pushes=part("other_task_pushed", "other_task"),
        latency=dict(p50_ms=round(harness.pct(timings, 0.5), 1), p95_ms=round(harness.pct(timings, 0.95), 1),
                     prompts=len(timings)),
        binary_errors=len(errors))


def table(n):
    """The numbers as a Markdown table, for a terminal and for a GitHub step summary."""
    share = lambda x: "%.0f%%" % (100.0 * x["numerator"] / x["denominator"]) if x["denominator"] else "n/a"
    count = lambda x, what: "%d of %d %s" % (x["numerator"], x["denominator"], what)
    rows = [
        ("Precision", share(n["precision"]), count(n["precision"], "injections are labeled useful for their case")),
        ("False injections", share(n["false_injections"]),
         count(n["false_injections"], "injections went to a case labeled \"nothing should be injected\"; ")
         + count(n["nothing_cases_injected"], "such cases got one")),
        ("Useful memories not injected", share(n["useful_not_injected"]),
         count(n["useful_not_injected"], "memories labeled useful for a case were not injected on it")),
        ("Near-miss injections", share(n["near_miss_injections"]),
         count(n["near_miss_injections"], "near-miss memories were injected on their case")),
        ("Carry-over", share(n["carry_over"]),
         count(n["carry_over"], "identifiers reached the later session of their handoff pair by its third real prompt")),
        ("Pushes to another task", share(n["other_task_pushes"]),
         count(n["other_task_pushes"], "later sessions on another task got a handoff record")),
        ("Recall hook latency", "p50 %.1f ms, p95 %.1f ms" % (n["latency"]["p50_ms"], n["latency"]["p95_ms"]),
         "%d timed prompts, process start included" % n["latency"]["prompts"]),
    ]
    s = n["set"]
    return "\n".join([
        "Monot %s on the public eval set: %d repos, %d sessions, %d memories, %d cases, %d handoff pairs. "
        "Binary errors: %d." % (n["version"], s["repos"], s["sessions"], s["memories"], s["cases"],
                               s["handoff_pairs"], n["binary_errors"]),
        "", "| Number | Value | Count |", "|---|---|---|"] + ["| %s | %s | %s |" % row for row in rows])


def main(argv=None):
    p = argparse.ArgumentParser(description="Replays the public eval set through the monot binary.")
    p.add_argument("--binary", default=harness.BINARY, help="the monot binary (default: target/release/monot)")
    p.add_argument("--json", metavar="OUT", help="also write the numbers to OUT as one JSON object")
    args = p.parse_args(argv)
    binary = os.path.abspath(args.binary)
    if not os.path.isfile(binary):
        sys.exit("no binary at %s; run cargo build --release --locked" % binary)
    version = subprocess.run([binary, "version"], capture_output=True, text=True).stdout.strip()
    memories, sessions = load()
    got, pushes, pushed, timings, errors = replay(binary, memories, sessions)
    n = numbers(version, memories, sessions, measure(sessions, got, pushes, pushed), timings, errors)
    print(table(n))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(n, fh, indent=2)
            fh.write("\n")


if __name__ == "__main__":
    main()
