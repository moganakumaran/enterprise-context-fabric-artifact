# v8 strengthening: status (2026-12-04)

Done, offline, US$0 (all in this folder, new files only, locks written before each run):
- A. gate_v8 and negative_controls_v8: with a recorded pre-rebind baseline the gate withholds all 384 mutants (M1 to M6 x 64), releases the 64 controls and the same 256 legitimate runs as v5. Without the baseline it still releases M6 (64 of 64), because the pre-rebind references are in neither the catalog nor the trace. This is assumption A4 applied to rebind events. The baseline is taken from the unmutated recorded event, so this simulates the extra trace field and is not a live recorder.
- C (changed). ECF negative controls on its own contract code: 128 of 128 controls pass; 4 x 128 handoff mutants and 2 x 64 rebind mutants are all refused with the stated code. The purpose mutant is refused by schema validation, because purpose is a schema constant and the PURPOSE_CHANGE branch cannot be reached. The live part of C was dropped: model-originated reference drift is covered by B.
- B code, tests and pilot script written (repair_model_faults.py). 14 development tests in this folder pass.

Not run, blocked:
- B pilot and held-out run need the Anthropic key in the environment. Loading it from scholarforge/.env was denied by the permission classifier, so no live call was made.
- D (OpenAI replicate): needs OPENAI_API_KEY set by the user, and a verified model id, parameters and prices (search results disagree: gpt-5.4 mini and nano rates differ between snippets, and unofficial sources list other names). Nothing written yet.

Ledger incident (mine): my first unit-test run called the live path with no safety cap. One call reserved US$0.008435 in stage `repair` (row id d106b9ff..., status `reserved`, charged 0). No request was sent, because no credential was available to that process and it raised before the HTTP call. The row stays in results/spending.sqlite (not edited, per the no-ledger-edits rule) and counts conservatively like the 10 earlier unsent reservations. Tests now set client.TOTAL_CAP=-1 and stub the synthesis call, so they cannot reserve.

## Update 2026-12-04 (later): B pilot and OpenAI probe
- Keys: the user said they are in scholarforge/.env. It holds ANTHROPIC_API_KEY and OPENAI_API_KEY (names checked, values never printed). Loaded into the process environment only.
- B pilot (development tasks, 1 repetition, injection off, fixed cue): 28 query proposals, 0 wrong, 2 denials. Pre-registered stop rule (below 10 percent wrong) applies: B stops, the cue is not tuned, no lock and no held-out run. Spend US$0.0414 (stage repair). Output: outputs/model_faults_pilot.json.
- OpenAI probe: GET /v1/models succeeded with the key (read-only, free). Chat candidates include gpt-4.1-mini, gpt-4o-mini, gpt-5-mini, gpt-5-nano, gpt-5.4-mini, gpt-5.4-nano, gpt-5.6-luna, gpt-6-luna.
- OpenAI official pricing page (standard tier, per 1M tokens, input / output; read by a fetch subagent, table structure flattened, verify against the live page): gpt-4.1-mini 0.40 / 1.60; gpt-4o-mini 0.15 / 0.60; gpt-5-mini 0.25 / 2.00; gpt-5-nano 0.05 / 0.40; gpt-5.4-mini 0.75 / 4.50; gpt-5.4-nano 0.20 / 1.25; gpt-5.6-luna 0.20 / 1.20; gpt-6-luna 0.10 / 0.50.
- D not started. Nothing sent to OpenAI except the model-list request.

## Update (v8 built)
- Second provider done: OpenAI gpt-4.1-mini, TPC-DS, US$0.2242 on its own ledger (615 requests incl. 15 smoke). ECF 0/160 vs 30/160, 40/140 vs 50/140, 220 vs 320 queries, gate = ECF, 600/600 parsed. outputs/second_provider_openai.json
- v8 manuscript built from committed v7: ECF_Reframed/enterprise_context_fabric_submission_v8.docx. See CHANGES_v8.md and DISCREPANCIES_v8.md. Nothing committed or pushed.
