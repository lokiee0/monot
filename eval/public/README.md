# Public eval set

Made-up Claude Code sessions, memories and labels that anyone can replay through the `monot` binary to get Monot's numbers. Everything here is invented: the repos (`tidepool`, `lanternfish`, `quillcart`), the people, the ticket IDs, the PR numbers, the commit hashes and the paths.

## Run it

```
cargo build --release --locked
python3 eval/public.py --binary target/release/monot --json out.json
```

The runner needs Python 3 and the binary, nothing else. It makes no model call and no network call, and it runs without `claude` on the `PATH`. Two runs give the same counts; only the latency differs. The replay builds a scratch home under `target/` and removes it at the end.

## What the set holds

| Path | What it is |
|---|---|
| `sessions/<repo>/<session>.jsonl` | One transcript, in the shape Claude Code writes. |
| `sessions/<repo>/<session>.labels.json` | The labels of that session. |
| `memories/<repo>/`, `memories/global/` | Memories in the format Monot stores. A memory exists from the date in its `source` line on. |
| `memories/builtin/<repo>/` | Memories in the format of Claude Code's built-in memory. |
| `trees/<repo>/` | The few repo files that pointer memories cite. Monot drops a pointer to a file that is gone. |

The sessions replay in time order, as one user working in the three repos over eleven days. Monot writes the handoff records itself during the replay, so the set holds none.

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

## The numbers

| Number | Numerator | Denominator |
|---|---|---|
| Precision | Injections of a memory labeled useful for its case | All injections by the gate |
| False injections | Injections on a case labeled "nothing should be injected" | All injections by the gate |
| Useful memories not injected | Memories labeled useful for a case that the gate did not inject on it | Memories labeled useful, counted once per case |
| Near-miss injections | Near-miss memories that the gate injected on their case | Near-miss memories, counted once per case |
| Carry-over | Labeled identifiers that a handoff record pushed by the later session's third real prompt holds | Labeled identifiers of all handoff pairs |
| Pushes to another task | Later sessions on another task that got a handoff record | Later sessions on another task |
| Recall hook latency | p50 and p95 of the `monot recall` run time in ms, process start included | One timing per case |

The false injections line also gives how many of the "nothing should be injected" cases got an injection. A memory that an earlier case of the same session received is not counted as "not injected" on a later case, because Monot injects a memory once per session. "Useful memories not injected" is wider than a miss in `GLOSSARY.md`: it also counts a useful memory that the search never scored.

## What the set does not measure

- **Extraction and picks.** Both need a model, so the runner turns both off. The memories here were written by hand, and every injection is the gate's. The quality of what extraction writes and of what a pick chooses is not in these numbers.
- **Expiry and stale records.** Monot compares both with today's date, so a replay of dated sessions cannot show them.
- **Live use.** The set is small and made up. Its numbers describe this set.

## Add a case

Add a transcript and its label file under `sessions/<repo>/`. The runner finds cases by walking the folder, and `eval/test_public.py` checks that every real prompt has a label.
