Monot 0.25.0 on the public eval set, run on 2026-12-19 (UTC) on Darwin arm64, picks by claude-sonnet-5-5.

The set: 3 repos, 18 sessions, 55 memories, 59 cases, 9 handoff pairs.

| Number | Gate alone | Default install: gate, picks and habit list | What is counted |
|---|---|---|---|
| Precision | 78%, 7 of 9 | 83%, 35 of 42 (gate 7 of 8, pick 28 of 34) | memories that reached Claude at a prompt and are labeled useful for the case, of all that reached it |
| False injections | 11%, 1 of 9; 1 of 16 such cases | 10%, 4 of 42 (gate 0, pick 4); 4 of 16 such cases | memories that reached a case labeled "nothing should be injected", of all that reached Claude |
| Near-miss injections | 0%, 0 of 17 | 0%, 0 of 17 (gate 0, pick 0) | near-miss memories that reached their case, of all near-miss labels |
| Useful memories not delivered | 86%, 48 of 56 | 23%, 13 of 56 | useful labels whose memory no route put into the session at or before the case |
| Deliveries by route | gate 9 | gate 8, pick 34, habit list 36 | gate injections, delivered picks and habit list lines |
| Carry-over | 86%, 25 of 29 | 86%, 25 of 29 | labeled identifiers in a handoff record pushed by the later session's third real prompt |
| Pushes to another task | 33%, 1 of 3 | 33%, 1 of 3 | later sessions on another task that got a handoff record |
| Recall hook latency | p50 9.8 ms, p95 15.5 ms, 59 prompts | p50 10.3 ms, p95 20.4 ms, 59 prompts | run time of `monot recall`, process start included |
| Binary errors | 0 | 0 | error lines in the binary's log |

Picks ran through claude-sonnet-5-5 in 171 s: 59 jobs, 59 model calls, tokens 128136 in and 9627 out; 34 delivered, 22 chose no memory, dropped: no_tool_call 3; errors: none. A model chooses the picks, so the default install's counts can differ between two runs.
