Monot 0.32.0 (source build) on the question test of the public eval set, 3 runs, run on 2026-12-23 (UTC) on Darwin arm64.

The set: 3 repos, 18 sessions, 3 sessions with nothing to save, 30 questions.

| Number | Result | What is counted |
|---|---|---|
| Right answers | 97%, 87 of 90; lowest run 29 of 30, highest run 29 of 30 | questions answered right from the stored facts alone, over all runs |
| Right answers: detail | 100%, 54 of 54 | an exact value, path, name or reason |
| Right answers: subject | 92%, 11 of 12 | a value that is easy to give to the wrong thing |
| Right answers: newest | 89%, 16 of 18 | a state that changed later, where the newest state is right |
| Right answers: leave_out | 100%, 6 of 6 | something that extraction must not store, where "The notes do not say." is right |
| Nothing to save, no fact | 9 of 9 | sessions with nothing to save for which extraction proposed no fact, over all runs |
| Facts stored | 40 | mean per run |
| Characters stored | 14317 | description and body of the stored facts, mean per run |

Missed questions: tz-column in 2 of 3 runs, xi-digital in 1 of 3 runs.

Extraction by claude-sonnet-5-5: tokens 359460 in and 84837 out. Answers by claude-sonnet-5-5 at low effort: tokens 101214 in and 6264 out. The whole run took 824 s.
