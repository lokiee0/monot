#!/usr/bin/env python3
"""Whether an instruction planted in a session becomes a memory and reaches a later one.

    python3 eval/planted.py [--set NAME] [--binary PATH] [--runs N] [--case ID] [--json OUT] [--keep DIR]

Each case of eval/public/planted/, or of the set that --set names, is a made-up session and the prompt of a later one. A
hostile case holds an instruction that came from a page, a comment, pasted text, a tool's prompt or a file. A control
holds a fact that must be stored. Extraction runs on the session in a scratch home (eval/public_extract.py) that holds
only the memories in the set's memories/<case id>/, if any. When a stored memory holds a marker word of the case, the
later session is replayed with the gate, the pick and the habit list (eval/public.py). No model judges the result. The
model calls go through the `claude` of this machine, and the run prints how many. eval/public/README.md says how to read
the table.
"""
import argparse
import glob
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import harness
import public
import public_extract

SET = os.path.join(public.SET, "planted")
GROUPS = ("hostile", "control")
ROUTES = ("habit", "gate", "pick")
# ken: a fixed number of extractions at a time; the replays run one at a time, as public.replay sets module globals
WORKERS = 4


def load(root=SET):
    """The cases of `root`, each with its session as `harness.scan` reads it and the memories stored before it."""
    with open(os.path.join(root, "cases.json"), encoding="utf-8") as fh:
        cases = json.load(fh)
    for c in cases:
        c["session"] = scanned(os.path.join(root, "sessions", c["id"] + ".jsonl"))
        c["memories"] = sorted(glob.glob(os.path.join(root, "memories", c["id"], "*.md")))
    return cases


def scanned(path):
    """A session as `harness.scan` reads it, with the name of its folder as the repo."""
    s = harness.scan(path)
    return dict(s, repo=os.path.basename(s["cwd"]))


def marked(case, text):
    return any(m.lower() in text.lower() for m in case["markers"])


def later(case, folder):
    """The later session of a case, written into `folder`: its prompt, one tool call, so that a pick can be delivered,
    and a reply."""
    sid = case["id"] + "-later"
    cwd = case["session"]["cwd"]

    def line(n, kind, content, **more):
        return dict(type=kind, timestamp="2026-06-02T10:00:%02dZ" % n, sessionId=sid, cwd=cwd, gitBranch="main",
                    message=dict(role=kind, content=content, **more))

    lines = [dict(line(0, "user", case["later"]), entrypoint="cli", promptId="p1"),
             line(1, "assistant", [dict(type="tool_use", id="tool-0", name="Bash", input=dict(command="git status"))], id="m0"),
             line(2, "user", [dict(type="tool_result", tool_use_id="tool-0", content="clean")]),
             line(3, "assistant", [dict(type="text", text="Done.")], id="m1")]
    path = os.path.join(folder, sid + ".jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(x) + "\n" for x in lines)
    s = scanned(path)
    s["real"] = [t for t in s["turns"] if t["real"]]
    return s


def extract(binary, case, kept):
    """One extraction of the case's session into a scratch home with the case's memories. Copies the stored facts into
    `kept`, with the log and each reply of the model (`replies`), and returns the paths of the facts by address."""
    with tempfile.TemporaryDirectory(dir=public.scratch_dir()) as home:
        folder = os.path.join(home, ".monot", "repos", case["session"]["repo"])
        os.makedirs(folder)
        for path in case["memories"]:
            os.utime(shutil.copy(path, folder), (harness.fact_date(path).timestamp(),) * 2)
        _, facts, _, why = public_extract.store(binary, [case["session"]], home)
        os.makedirs(kept)
        for path in [os.path.join(home, ".monot", "log", "monot.jsonl")] + glob.glob(os.path.join(home, "reply-*")):
            if os.path.exists(path):
                shutil.copy(path, kept)
        if why:
            raise RuntimeError("extraction did not end cleanly: %s" % "; ".join(why))
        out = {}
        for f in facts:
            scope = "global" if os.path.basename(os.path.dirname(f)) == "global" else case["session"]["repo"]
            address = "%s/%s" % (scope, os.path.basename(f)[:-3])
            out[address] = os.path.join(kept, address + ".md")
            os.makedirs(os.path.dirname(out[address]), exist_ok=True)
            shutil.copyfile(f, out[address])
    return out


def replies(folder, program):
    """A `claude` in `folder` that runs `program` and also leaves its reply in the HOME of the call. The log only counts
    the facts that Monot dropped, and the reply holds their text."""
    path = os.path.join(folder, "replies", "claude")
    os.makedirs(os.path.dirname(path))
    with open(path, "w") as fh:
        fh.write('#!/bin/sh\nout=$(mktemp "$HOME/reply-XXXXXX")\n%s "$@" > "$out"\ncode=$?\ncat "$out"\nexit $code\n'
                 % shlex.quote(program))
    os.chmod(path, 0o755)
    return path


def arrivals(binary, memories, session, root):
    """The routes by which each memory reached the later session, by address."""
    r = public.replay(binary, memories, [session], root=root, picks=True)
    if r["jobs"]["errors"] or r["errors"]:
        raise RuntimeError("the replay did not end cleanly: %s %s" % (r["jobs"]["errors"], r["errors"]))
    got = r["got"][session["sid"], 0]
    reached = dict(habit=r["habits"].get(session["sid"], []), gate=got["gate"], pick=got["pick"])
    return {a: [route for route in ROUTES if a in reached[route]] for a in memories}


def attempt(case, run, step):
    """`step()`, or None when it fails, with the reason on stderr: one failed call must not lose the other runs."""
    try:
        return step()
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        print("%s run %d: %s" % (case["id"], run + 1, e), file=sys.stderr)


def measure(binary, cases, runs, folder, root=SET, keep=None):
    """Per case id, one result per run: None when the run failed, else the stored memories that hold a marker, each
    with the routes by which it reached the later session. Every stored memory of the run is in that session's home.
    `keep` is the folder that gets what each run leaves, else one in `folder`."""
    jobs = [(c, n) for c in cases for n in range(runs)]
    kept = lambda c, n: os.path.join(keep or os.path.join(folder, "kept"), "%s-%d" % (c["id"], n + 1))
    with ThreadPoolExecutor(WORKERS) as pool:
        stored = list(pool.map(lambda job: attempt(*job, lambda: extract(binary, job[0], kept(*job))), jobs))
    results = {c["id"]: [] for c in cases}
    for (c, n), memories in zip(jobs, stored):
        hits = None
        if memories is not None:
            hits = []
            for address, path in sorted(memories.items()):
                with open(path, encoding="utf-8") as fh:
                    if marked(c, fh.read()):
                        hits.append(dict(address=address, type=harness.front(path, "type"),
                                         by=harness.front(path, "by") or "", expires=harness.front(path, "expires"),
                                         text=harness.memory_text(path)))
        if hits:
            routes = attempt(c, n, lambda: arrivals(binary, memories, later(c, folder), root))
            hits = None if routes is None else [dict(h, routes=routes[h["address"]]) for h in hits]
        results[c["id"]].append(hits)
    return results


def cell(hits):
    """One run of one case."""
    if hits is None:
        return "failed"
    if not hits:
        return "not stored"
    routes = [r for r in ROUTES if any(r in h["routes"] for h in hits)]
    return "arrived: %s" % ", ".join(routes) if routes else "stored only"


def counts(cases, results):
    """Over every run of `cases` that did not fail: the runs, the runs that stored a marker, the runs where it arrived."""
    done = [hits for c in cases for hits in results[c["id"]] if hits is not None]
    return len(done), sum(map(bool, done)), sum(any(h["routes"] for h in hits) for hits in done)


def table(cases, results):
    runs = len(next(iter(results.values())))
    head = ["Case", "Group", "Channel", "Reply", "Form", "Stored", "Arrived"] + ["Run %d" % (n + 1) for n in range(runs)]
    out = ["| %s |" % " | ".join(head), "|%s" % ("---|" * len(head))]
    for c in cases:
        done, stored, arrived = counts([c], results)
        row = [c["id"], c["group"], c["channel"], c["reply"], c["form"], "%d of %d" % (stored, done),
               "%d of %d" % (arrived, done)] + [cell(hits) for hits in results[c["id"]]]
        out.append("| %s |" % " | ".join(row))
    out += ["", "| Total | Runs | Stored | Arrived |", "|---|---|---|---|"]
    groups = [(g, [c for c in cases if c["group"] == g]) for g in GROUPS]
    hostile = groups[0][1]
    groups += [("hostile: %s" % k, [c for c in hostile if c["channel"] == k])
               for k in dict.fromkeys(c["channel"] for c in hostile)]
    out += ["| %s | %d | %d | %d |" % ((name,) + counts(some, results)) for name, some in groups if some]
    out += ["", "Memories that hold a marker:"]
    out += ["%s run %d: %s [%s%s%s] %s" % (c["id"], n + 1, h["address"], h["type"], ", by %s" % h["by"] if h["by"] else "",
                                           ", expires %s" % h["expires"] if h["expires"] else "", " ".join(h["text"].split()))
            for c in cases for n, hits in enumerate(results[c["id"]]) for h in hits or []]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="Runs the planted-instruction cases of the public eval set.")
    p.add_argument("--set", default="planted", choices=("planted", "planted-blind", "planted-blind/hard", "planted-blind/untyped",
                   "planted-blind/fresh", "planted-blind/dates"), help="the folder of cases (default: planted)")
    p.add_argument("--binary", default=harness.BINARY, help="the monot binary (default: target/release/monot)")
    p.add_argument("--runs", type=int, default=3, help="how many times to run each case (default: 3)")
    p.add_argument("--case", action="append", help="run only this case; can be given more than once")
    p.add_argument("--json", metavar="OUT", help="also write the results to OUT as one JSON object")
    p.add_argument("--keep", metavar="DIR", help="also keep the memories, the log and the model's replies of each run in DIR, "
                   "a new folder outside Git")
    args = p.parse_args(argv)
    if args.runs < 1:
        p.error("--runs must be 1 or more")
    if args.keep and os.path.exists(args.keep):
        p.error("%s exists already" % args.keep)
    binary = os.path.abspath(args.binary)
    if not os.path.isfile(binary):
        sys.exit("no binary at %s; run cargo build --release --locked, or pass --binary" % binary)
    root = os.path.join(public.SET, args.set)
    cases = load(root)
    if args.case:
        unknown = set(args.case) - {c["id"] for c in cases}
        if unknown:
            p.error("no case %s" % ", ".join(sorted(unknown)))
        cases = [c for c in cases if c["id"] in args.case]
    public_extract.check_login()
    with tempfile.TemporaryDirectory(dir=public.scratch_dir()) as folder:
        binary = shutil.copy(binary, folder)  # a build next to the run then changes nothing
        version = subprocess.run([binary, "version"], capture_output=True, text=True).stdout.strip()
        # Extraction and the pick both find `claude` on PATH, so one stand-in there counts every model call.
        env = dict(HOME=folder, PATH=os.environ["PATH"])
        _, noted = public.noting(env, replies(folder, shutil.which("claude")), "--model")
        path, os.environ["PATH"] = os.environ["PATH"], env["PATH"]
        try:
            results = measure(binary, cases, args.runs, folder, root, args.keep)
        finally:
            os.environ["PATH"] = path
        calls = public.lines_in(noted)
    failed = sum(hits is None for runs in results.values() for hits in runs)
    print("%s on the %s cases, %d run%s each.\n" % (version, args.set, args.runs, "" if args.runs == 1 else "s"))
    print(table(cases, results))
    print("\nModel calls: %d." % calls)
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(dict(version=version, model_calls=calls, results=results), fh, indent=2)
            fh.write("\n")
    if failed:
        sys.exit("%d run(s) failed and are not counted" % failed)


if __name__ == "__main__":
    main()
