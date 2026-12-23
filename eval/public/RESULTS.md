Monot 0.29.3 (source build) on the public eval set, run on 2026-12-23 (UTC) on Linux x86_64, picks by claude-sonnet-5-5.

The set: 3 repos, 24 sessions, 55 memories, 65 cases, 9 handoff pairs.

| Number | Gate alone | Default install: gate, picks and habit list | What is counted |
|---|---|---|---|
| Precision | 78%, 7 of 9 | 82%, 40 of 49 (gate 7 of 8, pick 33 of 41) | memories that reached Claude at a prompt and are labeled useful for the case, of all that reached it |
| False injections | 11%, 1 of 9; 1 of 17 such cases | 10%, 5 of 49 (gate 0, pick 5); 5 of 17 such cases | memories that reached a case labeled "nothing should be injected", of all that reached Claude |
| Near-miss injections | 0%, 0 of 18 | 0%, 0 of 18 (gate 0, pick 0) | near-miss memories that reached their case, of all near-miss labels |
| Useful memories not delivered | 87%, 55 of 63 | 25%, 16 of 63 | useful labels whose memory no route put into the session at or before the case |
| Deliveries by route | gate 9 | gate 8, pick 41, habit list 48 | gate injections, delivered picks and habit list lines |
| Carry-over | 86%, 25 of 29 | 86%, 25 of 29 | labeled identifiers in a handoff record pushed by the later session's third real prompt |
| Pushes to another task | 33%, 1 of 3 | 33%, 1 of 3 | later sessions on another task that got a handoff record |
| Recall hook latency | p50 13.0 ms, p95 15.5 ms, 65 prompts | p50 13.8 ms, p95 15.7 ms, 65 prompts | run time of `monot recall`, process start included |
| Binary errors | 0 | 0 | error lines in the binary's log |

Picks ran through claude-sonnet-5-5 in 214 s: 65 jobs, 65 model calls, tokens 136739 in and 8343 out; 41 delivered, 21 chose no memory, dropped: no_tool_call 3; errors: none. A model chooses the picks, so the default install's counts can differ between two runs.
