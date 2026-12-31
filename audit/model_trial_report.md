# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gpt-6.3-astra | 20040 / 188 | 8.099 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2 | gpt-6.3-astra | 17987 / 4751 | 99.655 s | edited 2 file(s) |
| 3 | blind_model_attempt_m3 | gpt-6.3-astra | 18555 / 65 | 5.312 s | edited 0 file(s) |
| 4 | blind_model_attempt_m4 | gpt-6.3-astra | 20748 / 5852 | 122.326 s | edited 3 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 52.456 s | exit 1; live availability ok for 2028-01-10T12:00:00 / LIVE CHECK FAIL: AssertionError: {'detail': 'DatabaseError: {\'S\': \'ERROR\', \'V\': \'ERROR\', \'C\': \'42601\', \'M\': \'syntax error at or near "IMMEDIATE"\', \'P\': \'7\', \'F\': \'scan.l\', \'L\': \'1244\', \'R\': \'scanner_yyerror\'}', 'code': 'internal_error'} |

## Calibration Summary

- Total API-metered tokens consumed: `77330` input tokens, `10856` output tokens.
- Distinct files modified autonomously by the blind model: `5` (`workspace/backend/marina_service.py, workspace/frontend/src/App.tsx, workspace/frontend/src/bookingLogic.js, workspace/frontend/src/types.ts, workspace/frontend/vite.config.ts`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`30008` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; live availability ok for 2028-01-10T12:00:00 | LIVE CHECK FAIL: AssertionError: {'detail': 'DatabaseError: {\'S\': \'ERROR\', \'V\': \'ERROR\', \'C\': \'42601\', \'M\': \'syntax error at or near "IMMEDIATE"\', \'P\': \'7\', \'F\': \'scan.l\', \'L\': \'1244\', \'R\': \'scanner_yyerror\'}', 'code': 'internal_error'}`).
