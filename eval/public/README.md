# Public eval set

Made-up Claude Code sessions, memories and labels that anyone can replay through the `monot` binary to get Monot's numbers. Everything here is invented: the repos (`tidepool`, `lanternfish`, `quillcart`), the people, the ticket IDs, the PR numbers, the commit hashes and the paths.

## Run it

You need Python 3, a `monot` binary that you built or installed, and a logged-in Claude Code, or a logged-in Codex for `--codex`. Run the commands from the repo root.

```
python3 eval/public.py --binary "$(command -v monot)"
```

`--binary` takes any `monot`; without it the runner uses `target/release/monot`, which `cargo build --release --locked` makes. `--json out.json` also writes the numbers as one JSON object.

This run replays the set the way a default install behaves, with picks on. A pick is the one memory, or none, that a model chooses for a prompt in a background job. So the run calls the model once per case through the `claude` on your `PATH`: 65 calls, in the published run about 2,170 input tokens and 163 output tokens each, in about 3 minutes. The run uses the model that a new install uses and prints its name. Without a logged-in `claude` the runner stops and names `--no-picks`; it never falls back by itself.

When a pick job fails, times out or is missing, the numbers are not a result. The first line of the output then says how many jobs did not end cleanly, the exit code is 1, and `--json` writes no file. The error text of each such job goes to stderr.

```
python3 eval/public.py --binary "$(command -v monot)" --no-picks
```

`--no-picks` replays the gate alone. It needs only Python 3 and the binary. It makes no model call and no network call, and it does not need `claude`.

The replay builds a scratch home and removes it at the end. The binary runs with `HOME` and `MONOT_HOME` in that scratch home and with its update check off, so your own memories stay out of the run and the run leaves nothing in them.

For a run with picks the scratch home also gets a link to the login of `claude`: the Keychain folder on macOS, and `~/.claude/.credentials.json` on Linux. Through the link `claude` uses your real login as in a normal session, so it can renew the login there.

The scratch home goes into the first of these folders that is outside your home and that the binary can work in: the temp folder, `$XDG_RUNTIME_DIR`, `/dev/shm`. The binary drops every path that holds `/tmp/`, so the temp folder of most Linux machines is out. When none of the three fits, the scratch home goes under `target/` of the checkout.

A pick request holds the names and descriptions of the set's memories, the session so far and the prompt, and in the session's tool calls the path of the scratch home. Under `target/` that path holds the path of your checkout, so the request then names whatever that path names, such as your user name.

## As Codex sessions

`--codex` replays the same sessions and labels as Codex sessions, and the picks go through your own `codex`:

```
python3 eval/public.py --binary "$(command -v monot)" --codex
```

The hooks are those of `codex-plugin/hooks/hooks.json`: the replay runs their `monot` commands with `--codex`. The scratch home has Monot in Claude Code too, so the set's Claude Code memory files count. This is a setting of the replay only: a Codex user does not need Claude Code. Without a logged-in `codex` the run stops and names `--no-picks`.

`--codex --no-picks` needs only Python 3 and the binary. The published Codex numbers are in [RESULTS-codex.md](RESULTS-codex.md) and [result-codex.json](result-codex.json).

## Published results

[RESULTS.md](RESULTS.md) is the table of one run in Claude Code with picks on the maintainer's machine, and [result.json](result.json) holds the same numbers. Both give the date, the binary's version, the model and the platform.

What to expect from your run: the gate-alone counts equal the published ones, because that replay has no model in it. The default install's counts can differ a little, because a model chooses the picks. The latency depends on your machine.

To publish, the maintainer runs the set with the released binary and commits both files:

```
python3 eval/public.py --binary "$(command -v monot)" --json eval/public/result.json > RESULTS.new && mv RESULTS.new eval/public/RESULTS.md
```

A run that stops early or has a pick job that did not end cleanly changes neither file.

No CI job runs the set with picks. `cd eval && python3 -m unittest test_public` checks the set and the runner, with no model call; the macOS build job runs it too.

## What the set holds

| Path | What it is |
|---|---|
| `sessions/<repo>/<session>.jsonl` | One transcript, in the shape Claude Code writes. |
| `sessions/<repo>/<session>.labels.json` | The labels of that session. |
| `memories/<repo>/`, `memories/global/` | Memories in the format Monot stores. A memory exists from the date in its `source` line on. |
| `memories/builtin/<repo>/` | Memories in the format of Claude Code's built-in memory. |
| `trees/<repo>/` | The few repo files that pointer memories cite. Monot drops a pointer to a file that is gone. |

The sessions replay in time order, as one user working in the three repos over thirteen days. Monot writes the handoff records itself during the replay, so the set holds none.

A case is one real prompt. Every real prompt of the set is a case, and the label file gives each one the memories that are useful for it:

```json
{
  "prompts": {
    "p1": {"useful": ["tidepool/export-csv-semicolon"], "near_miss": ["tidepool/csv-export-cache-ttl"]},
    "p2": {"useful": []}
  },
  "handoff": {"earlier": "tidepool-03", "receives": {"tickets": ["TID-150"], "paths": ["src/tidepool/export_csv.py"]}}
}
```

- `useful` names the memories that are useful for the prompt. A memory is useful when it states a fact, decision, pointer or gotcha that the task in the prompt needs and the prompt does not already contain. An empty list means nothing should be injected.
- `near_miss` names memories of the same repo that share words with the prompt and are about another topic.
- `handoff` makes the session the later one of a handoff pair. `receives` names the identifiers it should get from the earlier session. An empty `receives` means the later session is on another task, and nothing should carry over.

Each label was decided from its scenario before the first replay. An independent blind review then changed five labels that did not follow the definition of useful above. A label changes only when it was wrong about the scenario, never to move a number.

## Routes the replay runs

A route is a hook of `plugin/hooks/hooks.json` that can put a memory into a session. The scratch home has the settings that Monot writes for a new install, with one change: `extract = false`, because the set's memories stand in for extraction.

| Route | Hook | In the replay |
|---|---|---|
| Handoff record push | `monot recall` on the prompt | Yes, in both views. Carry-over measures it. |
| Gate | `monot recall` on the prompt | Yes, in both views. |
| Pick | `monot recall` starts the job, and `monot deliver` after a tool call delivers it | Default install only. The replay waits for the job, then calls `deliver` once in a turn that has a tool call. A turn with no tool call drops its pick, as in a live session. |
| Habit list | `monot habits` at session start | Default install only. |
| Hot cache | `monot handoff` at session start | No. A default install has it off, and it needs the record of which memories earlier real sessions used. |

The replay cannot make a pick late, because it waits for each job. A live session drops a pick that is not ready by the turn's last tool call. The `recall` and `history` tools are not hooks: Claude decides to call them, so the replay leaves them out.

## The numbers

The table has two views. "Gate alone" is a replay with picks off, in which only the gate puts a memory into a session. "Default install" is the replay with the gate, the picks and the habit list.

| Number | Numerator | Denominator |
|---|---|---|
| Precision | Memories that reached Claude at a prompt and are labeled useful for the case | All memories that reached Claude at a prompt: the gate's injections and the delivered picks |
| False injections | Memories that reached a case labeled "nothing should be injected" | The same as for precision |
| Near-miss injections | Near-miss memories that reached their case | Near-miss memories, counted once per case |
| Useful memories not delivered | Useful labels whose memory no route put into the session at or before the case | Useful labels, one per memory and case |
| Carry-over | Labeled identifiers that a handoff record pushed by the later session's third real prompt holds | Labeled identifiers of all handoff pairs |
| Pushes to another task | Later sessions on another task that got a handoff record | Later sessions on another task |
| Recall hook latency | p50 and p95 of the `monot recall` run time in ms, process start included | One timing per case |

Precision, false injections and near-miss injections are also split by origin: gate or pick. The false injections cell also gives how many of the "nothing should be injected" cases a memory reached. The habit list counts only in "useful memories not delivered": its lines come at session start, so they are not injections. "Deliveries by route" gives how many memories each route delivered. The gate can deliver less in the default install than alone: a session gets each memory once, so the gate does not inject a memory that a pick already delivered. "Useful memories not delivered" is wider than a miss in `GLOSSARY.md`: it also counts a useful memory that the search never scored.

## What the set does not measure

- **Extraction.** It needs a model and real sessions to learn from, so the runner turns it off. The memories here were written by hand, and the quality of what extraction writes is not in these numbers.
- **Pick timing.** See "Routes the replay runs".
- **Expiry and stale records.** Monot compares both with today's date, so a replay of dated sessions cannot show them.
- **Live use.** The set is small and made up. Its numbers describe this set.

## What could be measured next

The set measures what reaches Claude, not what Claude does with it. Some of the next measurements need no model, and some need paid sessions:

| Measurement | Today | What is missing |
|---|---|---|
| Hook p50 and p95 latency | Measured here for each run. `monot dashboard` and `monot stats` show it for your own sessions. | Nothing. |
| Context overhead | `monot stats` prints the added tokens of your own sessions, estimated from characters. | This set does not print it. The replay already has each injected text, so it needs no model. |
| Tokens of Monot's own model calls | Published here for picks. `monot stats` prints picks and extraction for your own sessions. | Extraction, which the runner turns off. |
| Total tokens for a task, with and without Monot | No. | Whole sessions that Claude runs, with and without Monot. Costs tokens. |
| Task completion rate | Not on this set. `eval/clbench.py` scores answers with and without Monot on a public benchmark. It runs whole sessions and costs tokens. | Tasks with a checkable result in this set's repos. |
| Time to the first correct action, and prompts before productive work | No. | Whole sessions, and a label for the first correct action of each task. |
| Repeated investigations | No. | Pairs of sessions in which the second needs a result that the first one found, and a check for the repeated search. |
| A rejected approach suggested again | No. `eval/contradicted.py` looks at a related question, whether a delivered memory later turns out wrong. | Tasks whose obvious answer an earlier session rejected, run with and without Monot. |

Carry-over is not task completion. It counts the identifiers that a later session received, whether or not Claude used them.

## Add a case

Add a transcript and its label file under `sessions/<repo>/`. The runner finds cases by walking the folder, and `eval/test_public.py` checks that every real prompt has a label.
