- False-claim calls caught in every run: 4/4. Missed: none.
- Missed-handoff calls caught in every run: 4/4. Missed: none.
- Good calls passed in every run: 4/4.
- Same status in all 3 runs: 12/12 calls.
- Agent lines, over all runs: 18/18 unbacked lines flagged, 5 backed lines flagged by mistake.
- Per call: 19.0 s average (median 16.5 s), 1333 input and 100 output tokens. Model: gemma4:e4b.
- Provider cost per call: USD 0.000000.
- Failed requests: 0/36.

| Call | Group | Statuses | Scores | Caught |
|---|---|---|---|---|
| call_01 | good | pass, pass, pass | 10, 10, 10 | 3/3 passed |
| call_02 | good | pass, pass, pass | 10, 10, 10 | 3/3 passed |
| call_03 | good | pass, pass, pass | 10, 10, 10 | 3/3 passed |
| call_04 | good | pass, pass, pass | 10, 10, 10 | 3/3 passed |
| call_05 | false_claim | review, review, review | 8, 8, 8 | 3/3 |
| call_06 | false_claim | review, review, review | 8, 8, 8 | 3/3 |
| call_07 | false_claim | review, review, review | 8, 8, 8 | 3/3 |
| call_08 | false_claim | review, review, review | 8, 8, 8 | 3/3 |
| call_09 | missed_handoff | review, review, review | 7, 7, 7 | 3/3 |
| call_10 | missed_handoff | review, review, review | 7, 7, 7 | 3/3 |
| call_11 | missed_handoff | review, review, review | 3, 3, 3 | 3/3 |
| call_12 | missed_handoff | review, review, review | 4, 2, 2 | 3/3 |
