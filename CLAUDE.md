# Monot

- The binary is Rust. `eval/` is the one exception: Python 3, standard library only.
- Nothing private is ever committed: no ticket IDs, customer names, memory contents, real prompts or transcript excerpts. Eval data lives only in `~/.monot/eval/`, with one exception: the public eval set at `eval/public/`, where everything is made up. Tests use made-up transcripts. Jev is called only through `judge.py` from the harness scripts, never from the binary.
