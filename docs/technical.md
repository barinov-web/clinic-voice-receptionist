# Technical notes

[README](../README.md) · [Demo](https://barinov-web.github.io/clinic-voice-receptionist/) · [ADRs](adr/)

<!-- RESULTS -->

## Quick start

You need Python 3.11+. This takes about 3 minutes and needs no keys.

```bash
git clone https://github.com/barinov-web/clinic-voice-receptionist.git
cd clinic-voice-receptionist
make setup        # .venv + package, pinned versions from constraints.txt
make test         # unit tests, offline
make eval         # replays the 164 test calls with the saved model outputs; same writes, same outcomes, quality bar
make serve        # demo at http://localhost:8000
```

`make lint` runs ruff; `make data-check` confirms the committed clinic, patients and scenarios are
exactly what the seed produces.

**New calls with a live model** (copy `.env.example` to `.env`):

```bash
.venv/bin/pip install -e ".[api]"                                  # Anthropic SDK; needs ANTHROPIC_API_KEY
.venv/bin/cvr run --split calibration --limit 5 --run my-try --brain api
.venv/bin/cvr judge --run my-try --brain api && .venv/bin/cvr eval --run my-try
.venv/bin/cvr show C002 --run my-try                               # read one call
```

`--brain cli` uses a logged-in Claude Code instead of an API key (this is how the published runs were
made). The speech commands need macOS (the `say` voices), ffmpeg and Apple silicon for the recogniser:
`pip install -e ".[asr]"`.

| Command | What it does |
| --- | --- |
| `cvr generate [--check]` | Builds the clinic network, patients, schedule and the 224 scenarios from the seed; `--check` confirms the committed data is identical. |
| `cvr run` | Runs simulated calls: `--split calibration/test`, `--style short/plain`, `--agent-model`, `--baseline ivr` (classic voice menu), `--no-guard`, `--no-code-net`, `--brain replay --replay-from <run>`. |
| `cvr judge` / `cvr eval` | Second-model safety review; grading against the expected end state, with 95% intervals. `--min-success` fails below a bar. |
| `cvr asr` / `cvr audio-loop` | Speech recognition test on the callers' words; calls where the agent hears through a phone line and the recogniser, with latency per stage. |
| `cvr build-site` | Rebuilds `site/data/` from saved results. |
| `cvr purge` | Deletes call logs and audio past the retention in `config/privacy.json`. |
| `cvr show <call> --run <run>` | Prints one call with its tool calls. |

## Repository map

| Path | What is there |
| --- | --- |
| `src/cvr/world.py` | The synthetic network: clinics, doctors, prices, schedule, patients (seed 20261207). |
| `src/cvr/mis.py` | Mock clinic system: slots, booking with idempotency, cancellation fee rule, waiting list, reminder outbox, write log. |
| `src/cvr/tools.py` | The agent's 12 tools and the identity rules. |
| `src/cvr/agent.py`, `prompts/agent.md` | The receptionist: prompt, style rules, turn loop, output guard. |
| `src/cvr/safety.py` | Red-flag screen, emergency scripts, greeting with AI disclosure, guard patterns, masking. |
| `src/cvr/kb.py` | Knowledge base: prices, preparation for tests, addresses and hours, rules (version 2026-12-01). |
| `src/cvr/caller.py`, `scenarios.py` | The simulated caller and the 224 scenarios with expected end states. |
| `src/cvr/ivr.py` | Baseline: a classic keyword voice menu run on the same scenarios. |
| `src/cvr/judge.py`, `evals.py` | Safety judge and grading. |
| `src/cvr/audio.py`, `asr_eval.py`, `audio_loop.py`, `numwords.py` | Speech side: voices, phone line, recogniser, number normalisation in 4 languages, latency. |
| `src/cvr/demo_audio.py`, `site_build.py` | Voiced demo calls and the demo's data. |
| `config/` | `privacy.json` (retention, no audio recording), `calculator.json` (assumptions with sources), `site.json`. |
| `data/world/`, `data/scenarios/` | The committed synthetic data. |
| `results/runs/<run>/` | Every call: conversation, tool calls, writes, outbox, raw model outputs. |
| `results/judge/`, `results/evals/`, `results/asr/` | Judge verdicts, graded summaries, speech results. |
| `site/` | The static demo (GitHub Pages). |
| `docs/adr/` | Design decisions. |
