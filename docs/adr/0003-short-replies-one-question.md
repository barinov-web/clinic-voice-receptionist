# ADR 0003: One short sentence and one question at a time

Status: accepted · 2026-12-07

## Context

On a live test of a real voice agent (the Bulatochka agent, see the README), long sentences sounded
robotic on the phone, and making the voice faster made the speech unclear. Text that reads well on a
screen is too long to listen to: a caller cannot scroll back, and two questions in one reply get one
answer.

## Decision

The receptionist's style rules (`agent.STYLES["short"]`): one short sentence of about 12 words, at
most two; one question at a time; no lists; no repeating the caller's words back in full. Everything
in a reply is read aloud, so no slash forms ("Pan/Pani"), ids or codes either.

To check that brevity does not cost accuracy, calibration round 1 ran the same 60 calibration calls
twice, with the same model, prompt and callers, changing only the style rules:

| Style | Task success | Words per reply | Questions per reply | Call length (est.) | Model cost per call |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain ("polite, clear and concise") | 55 of 60 | 33.6 | 0.70 | 1.58 min | $0.0118 |
| **Short (this decision)** | **55 of 60** | **18.9** | **0.62** | **1.29 min** | $0.0124 |

## Consequences

- Same success with replies 44% shorter and calls about 18% shorter. On a voice platform paid by the
  minute, shorter calls cost less, and the line is free sooner.
- The model cost per call is about the same: short replies need a few more turns, but the platform
  minutes, not the model, are most of the bill (see the calculator).
- 12 words is a guide, not a cap: a read-back before booking ("Tuesday 15 December, 9:20, Dr ...,
  Krzyki clinic, shall I book it?") needs more, and the prompt allows two sentences.
- Call length is estimated from the words (150 words a minute plus a pause per turn), not measured on
  audio.
