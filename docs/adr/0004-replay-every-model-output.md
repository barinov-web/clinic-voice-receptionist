# ADR 0004: Save every model output and replay it; no key needed to check the numbers

Status: accepted · 2026-12-07

## Context

The published numbers come from language models (the receptionist, the simulated caller and the
judge). Model calls cost money, need a key, and do not give the same answer twice. A reader who
clones the repository should be able to check every number without a key, and CI should catch a code
change that quietly changes a result.

## Decision

- **Three adapters behind one interface** (`brain.py`): the Anthropic API with your own key, the
  Claude Code CLI (used for the published runs) and `ReplayBrain`.
- **Every model output is saved with its call**: `results/runs/<run>/<call>.json` holds the
  conversation, the tool calls with their results, every write to the clinic system, the reminders in
  the outbox, and each raw model output under a key such as `C017/agent/3/1` (call, role, turn, step).
- **Replay runs the real code** (tools, clinic system, red-flag screen, output guard, grading) with the
  saved model outputs, then checks that the conversation, the writes, the outbox and the outcome are
  exactly the same as in the original run. `make eval` and CI do this for the whole held-out test and
  fail on any difference or if task success falls below the bar.
- **The demo is static.** The site reads files built from the saved runs; live calls are possible only
  locally, with your own key.

## Consequences

- A change in the tools, the clinic system or the safety code that would have changed a published call
  makes CI fail, even though no model is called.
- The saved answers were given to the prompts of that run, so replay first compares a fingerprint
  (sha256) of the receptionist's and the caller's prompts with the one saved in the run, and stops if
  they differ. A new prompt needs a new run with a model.
- Costs and latencies in the results are those of the original runs, not of the replay.
