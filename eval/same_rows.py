#!/usr/bin/env python3
"""Do the released binary and the build count a home the same? The daily rows and uses.jsonl of both, each over its
own copy of the home, must be equal in every byte but `written_at`.

    python3 eval/same_rows.py RELEASED [--build PATH] [--home PATH]

The home (default: MONOT_HOME, else ~/.monot) is only read. Each copy starts without eval/ and stats/, so each binary
counts every day again from the log and the transcripts. Run it while no coding session is running: a transcript that
grows between the two counts makes today's row differ. Prints `equal`, or what differs and exits 1.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import harness

WRITTEN_AT = re.compile(rb'"written_at":\d+')


def read(home, *name):
    path = os.path.join(home, *name)
    if not os.path.exists(path):
        return b""
    with open(path, "rb") as fh:
        return fh.read()


def differences(a, b):
    """What differs between the counts in the homes `a` and `b`, one line each; none when they are equal."""
    rows = [{json.loads(line)["day"]: line for line in read(home, "stats", "daily.jsonl").splitlines()} for home in (a, b)]
    if not any(rows):
        return ["daily.jsonl has no row"]
    out = []
    for day in sorted(set(rows[0]) | set(rows[1])):
        x, y = (side.get(day) for side in rows)
        if x is None or y is None:
            out.append("daily.jsonl %s: one side" % day)
        elif WRITTEN_AT.sub(b"", x) != WRITTEN_AT.sub(b"", y):
            x, y = json.loads(x), json.loads(y)
            fields = [k for k in sorted(set(x) | set(y)) if k != "written_at" and x.get(k, x) != y.get(k, y)]
            out.append("daily.jsonl %s: %s" % (day, ", ".join(fields) or "the bytes"))
    if read(a, "uses.jsonl") != read(b, "uses.jsonl"):
        out.append("uses.jsonl differs")
    return out


def run(released, build, home):
    """`differences` after each binary's stats job over its own copy of `home`. Both copies come from one snapshot, so
    both read the same log."""
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = os.path.join(tmp, "snapshot")
        shutil.copytree(home, snapshot, ignore=lambda folder, names: {"eval", "stats"} if folder == home else ())
        copies = []
        for name, binary in (("released", released), ("build", build)):
            copies.append(os.path.join(tmp, name))
            shutil.copytree(snapshot, copies[-1])
            subprocess.run([binary, "stats", "--job"], env=dict(os.environ, MONOT_HOME=copies[-1], MONOT_UPDATE="0"),
                           check=True)
        return differences(*copies)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("released", help="the released monot binary, such as the installed one")
    p.add_argument("--build", default=harness.BINARY, help="the built binary (default: target/release/monot)")
    p.add_argument("--home", default=os.environ.get("MONOT_HOME") or os.path.expanduser("~/.monot"))
    a = p.parse_args()
    found = run(a.released, a.build, a.home)
    print("\n".join(found) or "equal")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
