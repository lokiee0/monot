# Monot

- Before you finish: `python3 tests/repo_rules.py` and `cargo test`. After a change in `eval/` or in what the binary prints: `cargo build --release && (cd eval && python3 -m unittest)`.
- The scripts that call Jev also need the sensibility plugin; the tests do not.
- Nothing private is ever committed: no customer or company ticket IDs, customer names, memory contents, real prompts or transcript excerpts. Everything in tests and `eval/public/` is made up.
