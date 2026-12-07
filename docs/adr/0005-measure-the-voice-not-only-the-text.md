# ADR 0005: Measure the voice, not only the text

Status: accepted · 2026-12-07

## Context

Text simulations (also the test tools of voice platforms) check the logic of a call, but on a phone
line the errors that matter most are in hearing: a digit of a phone number, "piętnastego" heard as
"pięćdziesiątego", a surname spelled differently. A voice agent is also judged by how long the caller
waits after they stop talking.

## Decision

- **Speech recognition test** (`cvr asr`): caller turns from the test run that contain a name, a date, a
  time or a phone number are voiced with macOS voices (two speakers per language), sent through a
  simulated phone line (8 kHz, 300-3400 Hz, G.711 mu-law, pink noise at two levels) and transcribed
  with Whisper large-v3-turbo on the laptop. Measured per language: word error rate after numbers are
  written the same way on both sides, and whether every number, the phone number, the first name and
  the last name came through exactly. A second pass without the language hint shows what happens when
  the recogniser must guess the language.
- **Calls through the speech side** (`cvr audio-loop`): a subset of the test scenarios is run again
  with the agent hearing only the recogniser's transcript of the caller, so the effect of mishearing
  on task success is measured, not guessed.
- **Latency to the first sound, stage by stage**, on those calls: recognition after the caller stops,
  the model step(s) until there is something to say (or a short filler when a tool must run first),
  and text-to-speech of the first sentence. Reported as p50 and p95, both with the model's wall time
  through the CLI and with the API time it reports.
- Heavy steps (the recogniser) run through the shared queue `tools/mem_guard.py --queue`, one large
  model at a time on this 16 GB laptop.

## Consequences

- Synthetic voices are cleaner than real callers (no accent, no mumbling, no cross-talk), so the error
  rates are a lower bound and say nothing about a real line. The test shows *where* errors appear
  (digits, surnames, which language) and that a read-back before booking is necessary.
- The latency is an upper bound for this laptop setup, not a forecast for a hosted platform:
  production stacks stream recognition, model and voice and overlap them. The filler share shows how
  often the caller hears something before a tool result is back.
- No emotion or health is inferred from the voice, by design.
