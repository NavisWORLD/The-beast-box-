# C139 controlled native retention comparison (shadow)

Canonical pin 62,704 / cycle 139, full tensor SHA-256 `ceba4735766d5fdca48dbb7101e44b0c66d5b8f6138886ee2484bffbc7250640`. 49,994,832 native parameters; only the last native block's 1,049,341 parameters were adapted in isolated memory. All disk weights and restored tensor hash match. The locked plan predates updates. No teacher, retrieval, condition54 or history at scoring; native engine generation; max cache parity error 9.5367431640625e-06.

| Arm | Old untouched query forms | New untouched query forms | Untaught controls | Applied / attempted |
| --- | ---: | ---: | ---: | ---: |
| baseline | 0/12 | 0/16 | 0/12 | 0 |
| immediately after acquisition | 9/12 | not scored | 0/12 | 256 |
| unrelated only | 0/12 | 16/16 | 0/12 | 320/320 |
| fixed source replay | 12/12 | 16/16 | 0/12 | 320/320 |
| finite support-loss guard | 12/12 | 16/16 | 0/12 | 309/320 |

Both protected arms retain every one of the nine immediately correct untouched query forms, and answer three additional forms. All six original support questions were correct immediately (not counted as untouched). The finite guard performed 426 explicit support backtracking checks and rejected eleven attempts. Fixed replay has the same outcome with fewer checks and no rejected attempts on this panel, so the simpler replay is the first candidate to test in the normal trainer. The unrelated arm evaluates the same old support gradient but discards it. Both replay arms use four original support and four unrelated examples per attempt. This is active rehearsal during interference, not passive or indefinite retention. It measures a small synthetic factual panel, not all language, not autonomous awareness, not ordinary full-model training or a public pin upgrade. The separately locked approved-source panel is independent evidence from the previously missed original public TAUGHT lessons.

The adjacent opt-in candidate implementation reserves at most four of the existing chat slots, rotates screened source-derived prompt variants, and records kept draws and source-only NLL. Candidate 2 is deliberately isolated from best-state, normal recovery and final promotion. No existing loops are replaced, and heldout B and technical gates remain untouched. The normal 15-chat-row ratio is not the shadow 4:4 ratio and requires a fresh full trainer experiment before routing. Research architecture: Cory Shane Davis / CST.
