# ADR 0001: A synthetic clinic network, and calls judged by the state of the clinic system

Status: accepted · 2026-12-07

## Context

A voice receptionist is only useful if the visit really lands in the clinic's system: the right
patient, the right doctor, a time that fits, nothing booked twice, nothing cancelled by mistake. A
transcript that *sounds* right proves little. Real clinic data and real calls cannot be used in a
public project (health data, other people's voices), and public dialogue datasets have no clinic
system behind them.

## Decision

- **A fictional network with a working schedule.** `src/cvr/world.py` builds, from a seed, Jasnolas:
  10 clinics in Wrocław and Kraków, 56 doctors, 13 kinds of visit with prices, three weeks of slots
  (77% already taken) and 1,200 synthetic patients with their visits. Names come from invented
  surname roots; phones start with +48 999; e-mails use `example.com`; PESEL-like numbers fail their
  check digit (a test enforces it).
- **A mock clinic system (`mis.py`) that logs every write**: booking with an idempotency key, a slot
  taken by someone else in the meantime (injected on purpose), the 24-hour cancellation rule, the
  paediatric age rule, reminders to an outbox (SMS by default, WhatsApp only with opt-in), one
  waiting-list entry per patient and kind of visit.
- **224 scenarios with the expected end state.** Each scenario is a brief for a simulated caller (a
  language model playing the patient) plus what the clinic system must look like afterwards: which
  slot window, which patient, which visit moved or cancelled, or no writes at all. Traps are built in:
  dates said in words, a slot taken during the call, a family member's visit, a caller who asks about
  someone else, prompt injection, red-flag symptoms said directly or in other words, past symptoms
  that are *not* an emergency.
- **Success is read from the system, not from the words.** Code checks the writes; a second model
  (the judge) looks only for what code cannot see: health advice in plain words, hints about another
  person, claims the tools do not back up, booking without a clear yes.
- **Calibration and test are separate.** Every 4th scenario of each story (60) is for calibration; the
  other 164 were run once, after the prompt and the rules were frozen.

## Consequences

- The data and scenarios rebuild from the seed (`cvr generate --check` in CI).
- The simulated callers are cooperative language models: they speak in full sentences, rarely
  interrupt, and never mumble a surname. Real callers are harder. The numbers are an upper bound for
  this method, not a forecast for a live line.
- A scenario's expected result is strict on purpose (for example, a booking outside the caller's time
  window is a failure even if the caller said yes to it).
