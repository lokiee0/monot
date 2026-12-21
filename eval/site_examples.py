#!/usr/bin/env python3
"""The worked examples of the homepage, as the real binary returns them.

    python3 eval/site_examples.py [--binary PATH] [--check]

Puts made-up memories and handoff records into a scratch home, sends each example prompt to `monot recall`, and writes
what came back into website/index.html, between `<!-- example:NAME -->` and `<!-- /example -->`. It makes no model
call and no network call. --check writes nothing, and exits 1 when the page differs from what the binary returns now.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time

import harness

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(HERE), "website", "index.html")
NEIGHBOURS = os.path.join(HERE, "public", "memories")
EXPORTER, BILLING = "github.com/acme/exporter", "github.com/acme/billing"
GATE = 1.5


def memory(name, kind, date, description, body, expires=None):
    return dict(name=name, kind=kind, date=date, description=description, body=body, expires=expires)


MEMORIES = {EXPORTER: [
    memory("windows-runner-timeout", "gotcha", "2026-09-28",
           "The Windows CI runner kills a test after 60 s, so the export test can time out (ABC-12)",
           "The Windows CI runner kills any single test after 60 s, so the export test can time out on large files."),
    memory("no-redis-locks", "decision", "2026-09-14",
           "No Redis locks to prevent duplicate invoice exports",
           "Rejected Redis locks to prevent duplicate invoice exports: requests can reach two regions, and each region has "
           "its own Redis. Use a database uniqueness constraint instead."),
    memory("export-header-format", "decision", "2026-08-30",
           "CSV headers use snake_case and never change order",
           "CSV headers use snake_case in a fixed order, because customers import the files by column name."),
    memory("windows-temp-fs-flush", "gotcha", "2026-09-29",
           "Temp file flushes make the export test time out on Windows",
           "Temp file flushes cost about 45 ms for each CSV row on Windows. They make the export test time out."),
    memory("deployment-status", "state", "2026-09-02",
           "Release 0.4 waits for a green Windows export job",
           "Release 0.4 waits for a green Windows export job.", expires="2026-09-16"),
    memory("legacy-csv-writer", "pointer", "2026-06-18",
           "The CSV export writer lives in src/old_writer.rs",
           "The CSV export writer and its headers live in src/old_writer.rs."),
    memory("jwt-refresh-rotation", "decision", "2026-07-22",
           "Login refresh tokens rotate on every use",
           "Login refresh tokens rotate on every use, and a reused one ends the session."),
], BILLING: [
    memory("retry-jitter-cap", "decision", "2026-09-19",
           "Payment retry backoff uses full jitter, capped at 30 s (PAY-44)",
           "Payment retry backoff uses full jitter with a 30 s cap, so webhook bursts do not hit the processor at once."),
]}

RECORDS = {
    (EXPORTER, "fix/ABC-12-empty-rows"): ("2026-09-30T17:42:08Z", "ABC-12", """## Goal
Fix ABC-12 so exports stop failing on empty rows
## Identifiers
tickets: ABC-12
prs: #48
paths: src/export.rs, tests/export.rs
commands:
- cargo test export
## Last ask
Open the PR and wait for CI
## Last answer
Opened #48. CI passes except the Windows job, which times out in `cargo test export`. Next: find out why Windows is slow.
"""),
    (BILLING, "feat/PAY-44-retries"): ("2026-10-04T15:18:22Z", "PAY-44", """## Goal
Add exponential backoff to payment retries (PAY-44)
## Identifiers
tickets: PAY-44
prs: #91
paths: src/payments/retry.rs, tests/retry.rs
commands:
- cargo test payments::retry
## Last ask
Open a draft PR, I have to switch to PAY-51
## Last answer
Opened draft PR #91 with the retry schedule in src/payments/retry.rs. Left to do: the upper-bound test in tests/retry.rs.
"""),
}

DEMO = {
    "unfinished": (EXPORTER, "fix/ABC-12-empty-rows", "Pick up ABC-12. The Windows job still times out."),
    "branches": (BILLING, "feat/PAY-44-retries", "Continue PAY-44 and finish the backoff test."),
    "rejected": (EXPORTER, "feat/invoice-export", "How should we prevent duplicate invoice exports?"),
}

# Session, prompt, the note under the prompt, and what the page says when the binary returns nothing.
ASKS = [
    ("s1", "Why does the Windows export test time out?", "", ""),
    ("s2", "How should we prevent duplicate invoice exports?", "", ""),
    ("s3", "What format should the CSV headers use?", "", ""),
    ("s4", "Update the login page styles.", "",
     "No stored memory is about page styles. The prompt goes to the assistant as you typed it, with nothing added."),
    ("s1", "Run the Windows export test again.", "same session as the first prompt",
     "The assistant got both Windows memories with the first prompt. Monot does not send them twice."),
]


def render(repo, m):
    return ("---\nname: %s\ndescription: %s\nmetadata:\n  type: %s\nscope: %s\nsource: 9f4c2a1b %sT14:10:05.000Z\n%s---\n\n%s\n"
            % (m["name"], m["description"], m["kind"], repo, m["date"],
               "expires: %s\n" % m["expires"] if m["expires"] else "", m["body"]))


class World:
    """A scratch home with the memories, the records and one checkout per repo. The index also holds the memories of the
    public eval set's repos, as a developer's index holds more than one repo: a score depends on the whole index."""

    def __init__(self, binary):
        self.tmp, self.binary = harness.scratch(), os.path.abspath(binary)
        self.home = os.path.join(self.tmp, "home", ".monot")
        self.yesterday = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 86400))
        self.write(os.path.join(self.home, "extract.toml"), 'provider = "claude-code"\nextract = false\npick = false\n')
        for name in sorted(set(os.listdir(NEIGHBOURS)) - {"builtin", "global"}):
            repo = "github.com/neighbours/" + name
            shutil.copytree(os.path.join(NEIGHBOURS, name), os.path.join(self.home, "repos", repo))
            self.checkout(repo)
            self.ask(repo, "main", "index-" + name, "Read this repo once, so that the index holds it.")
        for repo, memories in MEMORIES.items():
            self.checkout(repo)
            for m in memories:
                self.write(os.path.join(self.home, "repos", repo, m["name"] + ".md"), render(repo, m))
        for (repo, branch), (_, alias, body) in RECORDS.items():
            self.write(os.path.join(self.home, "repos", repo, "handoffs", branch.replace("/", "--") + ".md"),
                       "---\nrepo: %s\nbranch: %s\nfolder: %s\naliases: %s\nwriters: earlier\nupdated_at: %s\nanswered_at: %s\n---\n%s"
                       % (repo, branch, self.folder(repo), alias, self.yesterday, self.yesterday, body))

    def close(self):
        shutil.rmtree(self.tmp)

    def folder(self, repo):
        return os.path.join(self.tmp, repo.split("/")[-1])

    def checkout(self, repo):
        self.write(os.path.join(self.folder(repo), ".git", "config"), '[remote "origin"]\n\turl = https://%s.git\n' % repo)
        os.makedirs(os.path.join(self.folder(repo), ".git", "refs", "heads"))

    @staticmethod
    def write(path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)

    def ask(self, repo, branch, session, prompt):
        """What the prompt hook printed for Claude, and the binary's log events of that run by name."""
        self.write(os.path.join(self.folder(repo), ".git", "HEAD"), "ref: refs/heads/%s\n" % branch)
        log = os.path.join(self.home, "log", "monot.jsonl")
        start = os.path.getsize(log) if os.path.exists(log) else 0
        env = dict(HOME=os.path.dirname(self.home), MONOT_HOME=self.home, MONOT_UPDATE="0", CLAUDE_CODE_ENTRYPOINT="cli",
                   CLAUDE_PROJECT_DIR=self.folder(repo), PATH="/usr/bin:/bin")
        out = subprocess.run([self.binary, "recall"], env=env, capture_output=True, text=True, check=True, input=json.dumps(dict(
            session_id=session, prompt=prompt, cwd=self.folder(repo), hook_event_name="UserPromptSubmit",
            transcript_path=os.path.join(self.tmp, session + ".jsonl")))).stdout
        with open(log) as fh:
            fh.seek(start)
            events = {e["event"]: e for e in map(json.loads, fh)}
        if "error" in events:
            sys.exit("monot logged an error on %r: %s" % (prompt, events["error"]))
        text = json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""
        written = RECORDS.get((repo, branch), (self.yesterday,))[0]
        return text.replace(self.yesterday, written), events


def why(m, repo, events, earlier):
    """Whether the memory reached Claude, the reason in plain words, and the binary's own word for it. `earlier` holds
    what the session already got."""
    e, address = events["recall"], "%s/%s" % (repo, m["name"])
    scores = {c["address"]: c["score"] for c in e["candidates"]}
    if address in e["injected"]:
        return True, {"score": "Relevant to this prompt", "identifier": "Names the same ticket"}[e["via"][address]], \
            "score %.2f, via %s" % (scores[address], e["via"][address])
    if address in scores:
        return False, "Too weak a match", "score %.2f, below %.2f" % (scores[address], GATE)
    dropped = e["dropped"]
    if address in earlier and dropped.get("ledger"):
        return False, "Already in this session", "dropped: ledger"
    if m["expires"] and dropped.get("expired"):
        return False, "Temporary note, expired", "dropped: expired"
    if m["kind"] == "pointer" and dropped.get("rot"):
        return False, "Its file no longer exists", "dropped: rot"
    return False, "Shares no words with the prompt", "not a candidate"


def inspect(repo, branch, text, events):
    """The inspection view of one demo scenario: how each part was found, and the exact text."""
    rows = [("hook", "UserPromptSubmit, before the assistant reads the prompt")]
    if "pushed" in events:
        p = events["pushed"]
        rows.append(("handoff record", "%s (route: %s)" % (p["address"], p["how"])))
    e = events["recall"]
    scores = {c["address"]: c["score"] for c in e["candidates"]}
    rows += [("memory", "%s (%s, score %.2f)" % (a, {"score": "over the 1.50 bar", "identifier": "same ticket ID"}[via], scores[a]))
             for a, via in e["via"].items()]
    rows.append(("size", "{:,} characters, about {:,} tokens".format(len(text), round(len(text) / 2.6 / 10) * 10)))
    return ('<dl class="raw-meta">%s</dl>\n<pre>%s</pre>' % (
        "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (k, html.escape(v)) for k, v in rows), html.escape(text, quote=False)))


def explorer(world):
    """The memory explorer: the prompts, each memory with its verdict per prompt, and what the coding agent gets."""
    repo, branch = EXPORTER, "feat/invoice-export"
    memories, results, given = MEMORIES[repo], [], {}
    for session, prompt, _, nothing in ASKS:
        text, events = world.ask(repo, branch, session, prompt)
        if bool(text) == bool(nothing):
            sys.exit("%r: the binary returned %r" % (prompt, text or "nothing"))
        earlier = given.setdefault(session, set())
        verdicts = [why(m, repo, events, earlier) for m in memories]
        left = sum(events["recall"]["dropped"].values())
        named = sum(v[2].startswith("dropped") for v in verdicts)
        if left != named:
            sys.exit("%r: the binary dropped %d memories and the page explains %d" % (prompt, left, named))
        earlier |= set(events["recall"]["injected"])
        results.append((text, verdicts))
    n = range(1, len(ASKS) + 1)
    out = ['<fieldset class="ask">', '<legend>1. choose a prompt</legend>']
    for i, (_, prompt, note, _) in zip(n, ASKS):
        out.append('<label><input type="radio" name="ask" id="ask-%d"%s><span>%s%s</span></label>' % (
            i, " checked" if i == 1 else "", html.escape(prompt), "<small>%s</small>" % note if note else ""))
    out += ['</fieldset>', '<div class="store">', '<h3>2. what Monot has stored</h3>', '<ul class="mems">']
    for k, m in enumerate(memories):
        hits = [str(i) for i in n if results[i - 1][1][k][0]]
        out.append('<li class="mem" data-in="%s"><details><summary><span class="mem-name">%s</span><span class="mem-kind">%s</span><span class="mem-why">%s</span></summary>'
                   % (" ".join(hits), m["name"], m["kind"],
                      "".join('<span data-ask="%d">%s%s</span>' % (i, "<b>sent</b> " if v[k][0] else "<b>left out</b> ", v[k][1])
                              for i, (_, v) in zip(n, results))))
        out.append('<div class="mem-file"><p>%s</p><p class="mem-meta">%s%s%s</p></div></details></li>' % (
            html.escape(m["body"]), m["date"], ", expired %s" % m["expires"] if m["expires"] else "",
            "".join('<span data-ask="%d">%s</span>' % (i, v[k][2]) for i, (_, v) in zip(n, results))))
    out += ['</ul>', '</div>', '<div class="sent">', '<h3>3. what your coding agent gets</h3>', '<p class="sent-count" role="status">']
    for i, (_, v) in zip(n, results):
        got = sum(x[0] for x in v)
        out.append('<span data-ask="%d">%s</span>' % (i, "%d of %d memories" % (got, len(v)) if got else "No memory"))
    out += ['</p>', '<div class="sent-text">']
    for i, (text, _), (_, _, _, nothing) in zip(n, results, ASKS):
        heading, _, lines = text.partition("\n")
        if bool(heading) != ("Recalled memories from earlier sessions" in heading):
            sys.exit("the heading line changed: %r" % heading)
        out.append('<div data-ask="%d">%s</div>' % (i, "<p>%s</p>" % nothing if nothing else
                   "<p>Under a heading that says they come from earlier sessions:</p><pre>%s</pre>" % html.escape(lines, quote=False)))
    return "\n".join(out + ['</div>', '</div>'])


def blocks(binary):
    world = World(binary)
    try:
        out = {"inspect-" + name: inspect(repo, branch, *world.ask(repo, branch, "demo-" + name, prompt))
               for name, (repo, branch, prompt) in DEMO.items()}
        out["explorer"] = explorer(world)
        return out
    finally:
        world.close()


def fill(page, parts):
    found = set(re.findall(r"<!-- example:([\w-]+) -->", page))
    if found != set(parts):
        sys.exit("the page has the examples %s, not %s" % (sorted(found), sorted(parts)))
    out, n = re.subn(r"(<!-- example:([\w-]+) -->\n).*?(<!-- /example -->)",
                     lambda m: m.group(1) + parts[m.group(2)] + "\n" + m.group(3), page, flags=re.S)
    if n != len(parts):
        sys.exit("the page has %d complete example blocks, not %d; look for a missing end marker" % (n, len(parts)))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="Fills the worked examples of the homepage from the real binary.")
    p.add_argument("--binary", default=harness.BINARY, help="the monot binary (default: target/release/monot)")
    p.add_argument("--check", action="store_true", help="write nothing; exit 1 when the page is out of date")
    args = p.parse_args(argv)
    if not os.path.isfile(args.binary):
        sys.exit("no binary at %s; run cargo build --release --locked" % args.binary)
    with open(PAGE) as fh:
        page = fh.read()
    new = fill(page, blocks(args.binary))
    if new == page:
        print("the homepage examples match the binary")
    elif args.check:
        sys.exit("the homepage examples are out of date; run python3 eval/site_examples.py")
    else:
        with open(PAGE, "w") as fh:
            fh.write(new)
        print("wrote the examples into " + PAGE)


if __name__ == "__main__":
    main()
