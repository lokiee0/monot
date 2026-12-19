# Monot

- `eval/` uses only the Python 3 standard library, so its scripts run with no install step.
- `cargo test` tests the binary. After a change in `eval/`, run `cargo build --release` and then `cd eval && python3 -m unittest`, because CI does not run these tests and the ones that need the release binary are skipped without it.
- Nothing private is ever committed: no ticket IDs from a customer or company tracker, customer names, memory contents, real prompts or transcript excerpts. Eval data lives only in `~/.monot/eval/`, with one exception: the public eval set at `eval/public/`, where everything is made up. Tests use made-up transcripts. Jev is called only through `eval/judge.py` from the harness scripts, never from the binary.
