# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gpt-6.3-astra | 19705 / 193 | 8.696 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2 | gpt-6.3-astra | 17652 / 5046 | 105.987 s | edited 2 file(s) |
| 3 | blind_model_attempt_m3 | gpt-6.3-astra | 18220 / 71 | 6.044 s | edited 0 file(s) |
| 4 | blind_model_attempt_m4 | gpt-6.3-astra | 20413 / 4750 | 99.469 s | edited 2 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 6.276 s | exit 1 |

## Calibration Summary

- Total API-metered tokens consumed: `75990` input tokens, `10060` output tokens.
- Distinct files modified autonomously by the blind model: `4` (`workspace/backend/marina_service.py, workspace/frontend/src/App.tsx, workspace/frontend/src/bookingLogic.js, workspace/frontend/vite.config.ts`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`30706` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1`).
