# Monot

- `eval/` uses only the Python 3 standard library, so there is no Python package to install. The scripts that call Jev also need the sensibility plugin; the tests do not.
- `cargo test` tests the binary. After a change in `eval/`, run `cargo build --release` and then `cd eval && python3 -m unittest`, because CI does not run these tests and the ones that need the release binary are skipped without it.
- Nothing private is ever committed: no ticket IDs from a customer or company tracker, customer names, memory contents, real prompts or transcript excerpts. Eval data lives only in `~/.monot/eval/`, with one exception: the public eval set at `eval/public/`, where everything is made up. Tests use made-up transcripts. Jev is called only through `eval/judge.py` from the harness scripts, never from the binary.
