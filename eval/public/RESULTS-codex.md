Monot 0.29.0 on the public eval set as Codex sessions, run on 2026-12-21 (UTC) on Darwin arm64, picks by gpt-6-luna.

The set: 3 repos, 18 sessions, 55 memories, 59 cases, 9 handoff pairs.

| Number | Gate alone | Default install: gate, picks and habit list | What is counted |
|---|---|---|---|
| Precision | 78%, 7 of 9 | 80%, 37 of 46 (gate 7 of 8, pick 30 of 38) | memories that reached Codex at a prompt and are labeled useful for the case, of all that reached it |
| False injections | 11%, 1 of 9; 1 of 16 such cases | 11%, 5 of 46 (gate 0, pick 5); 5 of 16 such cases | memories that reached a case labeled "nothing should be injected", of all that reached Codex |
| Near-miss injections | 0%, 0 of 17 | 6%, 1 of 17 (gate 0, pick 1) | near-miss memories that reached their case, of all near-miss labels |
| Useful memories not delivered | 86%, 48 of 56 | 18%, 10 of 56 | useful labels whose memory no route put into the session at or before the case |
| Deliveries by route | gate 9 | gate 8, pick 38, habit list 36 | gate injections, delivered picks and habit list lines |
| Carry-over | 86%, 25 of 29 | 86%, 25 of 29 | labeled identifiers in a handoff record pushed by the later session's third real prompt |
| Pushes to another task | 33%, 1 of 3 | 33%, 1 of 3 | later sessions on another task that got a handoff record |
| Recall hook latency | p50 9.7 ms, p95 11.1 ms, 59 prompts | p50 10.3 ms, p95 20.5 ms, 59 prompts | run time of `monot recall`, process start included |
| Binary errors | 0 | 0 | error lines in the binary's log |

Picks ran through gpt-6-luna in 359 s: 59 jobs, 59 model calls, tokens 204304 in and 6431 out; 38 delivered, 19 chose no memory, dropped: no_tool_call 2; errors: none. A model chooses the picks, so the default install's counts can differ between two runs.
