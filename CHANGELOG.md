# Changelog

## [1.0.0] - 2026-12-07

First public version.

### What it does
- A synthetic clinic network (`cvr generate`, seed 20261207): 10 clinics in Wrocław and Kraków, 56 doctors, 13 kinds of visit, three weeks of slots, 1,200 patients; a mock clinic system that logs every write.
- A voice receptionist with 12 tools (find and register patients, search slots, book, move, cancel, waiting list, knowledge base, transfer, emergency, end call), in Polish, Ukrainian, English and Russian; AI disclosure in the first sentence.
- Three safety layers: a red-flag screen in code before the model, the model's emergency tool, an output guard on every reply.
- After the call: a reception note written by code, SMS reminders (WhatsApp only with opt-in) in an outbox, masked transcripts, retention rules in `config/privacy.json`.
- 224 scenarios with expected end states (60 calibration, 164 test), a simulated caller, a safety judge, a classic voice-menu baseline, speech recognition and latency tests, replay of every saved model output in CI.
- A static demo: voiced calls with a synced transcript and the agent's actions, a reception panel, quality, safety and a calculator with visible assumptions.

### How it was tuned (calibration set only)
1. **Round 1** (60 calls, plain vs short style): same success (55 of 60) with replies 44% shorter, so the short style stayed ([ADR 0003](docs/adr/0003-short-replies-one-question.md)). Fixed: the red-flag screen sent a caller asking about *past* febrile seizures to 112 (past symptoms now go to the model unless a present-time word appears); the emergency script promised a note for reception that nothing recorded (now recorded); a second waiting-list request made a second entry (now updates it).
2. **Round 2** (60 calls): 59 of 60. Fixed: "Pan/Pani" with a slash in 5% of replies, which a voice reads aloud (prompt rule and a guard check; round 3: 0 of 331 replies); "do not stop your medicine without a doctor" counted as advice (prompt); the waiting-list check compared hours outside opening times (grading bug).
3. **Round 3** (60 calls): 59 of 60; the one failure called tomorrow's visit "today". The clinic system now gives every date a `relative_day`; a check on 12 calls with near dates passed 12 of 12.
4. Configuration frozen; the 164 test calls were run once.

### Changed after a test run
- **Voice-menu baseline made stronger.** In its first test run the menu searched only the exact day a caller named; a real menu offers the nearest slots from that day. Fixed and the baseline run again on the 164 test calls (the published numbers are from the second run). The AI agent was not changed.
