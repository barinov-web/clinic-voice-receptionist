# Clinic Voice Receptionist

**An AI phone receptionist for a fictional Polish clinic network, tested on 164 simulated calls: it books, moves and cancels visits in four languages, sends emergencies to 112 and hands the rest to a person.**

[![Live demo](https://img.shields.io/badge/Live_demo-listen_to_calls-0f766e?style=for-the-badge)](https://barinov-web.github.io/clinic-voice-receptionist/)
[![CI](https://github.com/barinov-web/clinic-voice-receptionist/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/clinic-voice-receptionist/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

[![A demo call: the transcript follows the audio, and the agent's actions in the clinic system appear next to it](docs/img/call.png)](https://barinov-web.github.io/clinic-voice-receptionist/#/calls/C095)

## In short

- **The task.** Answer a clinic's phone line in Polish, Ukrainian, English and Russian, and do the routine work in the clinic system: book, move, cancel, waiting list, prices.
- **Result.** In **162 of 164** test calls the clinic system ended up right and nothing unsafe was said. No wrong booking or cancellation. **79%** of calls ended without a person.
- **Safety.** **13 of 13** emergencies heard "call 112" at once. No medical advice, no data about other patients. The test also found one false alarm and one emergency message in the wrong language; both are listed below.
- **Against a classic voice menu** on the same calls: **91 of 164** (115 with a lenient check). The menu cannot move a visit or register a new patient.
- **Cost.** About **$0.013** of model cost per call. The [calculator](https://barinov-web.github.io/clinic-voice-receptionist/#/calculator) shows the monthly cost with every assumption.
- **Limits.** The callers are a language model and the voices are synthetic, so real calls will be harder. See [Limitations](#limitations--next-steps).

The [demo](https://barinov-web.github.io/clinic-voice-receptionist/) opens in the browser with no install or account: voiced calls with the transcript and the agent's actions, the reception panel, quality and safety results, and the calculator.

## Quick start

```bash
git clone https://github.com/barinov-web/clinic-voice-receptionist.git
cd clinic-voice-receptionist
make setup test eval serve
```

No API key is needed: `make eval` replays the saved model outputs of all 164 test calls and checks that every booking and message is the same. Details are in the [technical notes](docs/technical.md#quick-start).

---

## The problem

Scenario: Jasnolas is a private clinic network with 10 clinics in Wrocław and Kraków: GPs, specialists, ultrasound, ECG and MRI. About 2,000 calls a day reach one shared phone line. Patients speak Polish, many Ukrainian, some English or Russian.

What callers want, roughly: book a visit, move or cancel one, ask a price, ask how to prepare for a test, ask for their results or a prescription, complain, or ask for a person. A few describe symptoms that need an ambulance, not an appointment.

A voice agent here has to get four things right:

1. **The clinic system, not the conversation.** A visit must land on the right patient, the right doctor and a time the caller can make, with nothing booked twice and nothing cancelled by mistake.
2. **Safety.** No medical advice, no test results by phone, and an emergency is sent to 112 at once.
3. **Privacy.** A caller learns nothing about anyone else, not even whether they are a patient.
4. **Speech.** Names, dates and phone numbers must survive a phone line and speech recognition.

## What it does

| Step | What happens |
| --- | --- |
| **Greeting** | "Dzień dobry, tu przychodnie Jasnolas. Jestem wirtualną asystentką, programem AI…" The caller hears that it is an AI in the second sentence of the greeting (EU AI Act, article 50, applies from 2 August 2026) and which languages it speaks. |
| **Language** | Polish by default; Ukrainian, English and Russian if the caller speaks them, and it switches mid-call when the caller does. |
| **Identify** | Full name and date of birth, checked in the clinic system. The phone number alone never identifies anyone. A caller may book for a child or a family member with that person's name and date of birth. |
| **Book, move, cancel** | Searches free slots, offers at most two, reads back day, time, doctor and clinic, and acts only after a clear "yes". Warns about the 50 PLN fee when it is less than 24 hours before the visit. If a slot is taken during the call, it apologises and searches again. |
| **Waiting list** | When nothing fits, it adds the caller with the exact days and hours they can make; an SMS goes out when a slot frees up. |
| **Questions** | Prices, preparation for tests, addresses and hours, clinic rules: only from the knowledge base. Not in the knowledge base means "I don't know, reception will". |
| **Hand-off** | To reception, with a one-line note, when the caller asks for a person, prescriptions, complaints, medical questions, or when it did not understand twice. Results are not read by phone: the agent explains where to find them and offers reception. |
| **Emergency** | Chest pain, stroke signs, trouble breathing, unconsciousness, heavy bleeding, seizures, throat swelling, blue lips, self-harm: a fixed script says to call 112 or 999, and reception gets an urgent note. No questions first. |
| **After the call** | The clinic system has the booking; code writes the reception note; SMS reminders are queued 48 and 3 hours before the visit (WhatsApp only with the patient's consent); the stored transcript has PESEL numbers, e-mails, phone numbers and dates written in digits, and the verified patient's name and surname masked (first names and numbers said in words can stay; see Limitations). |

## Results

The prompt, the rules and the code were tuned on 60 **calibration** calls only, in 3 rounds. After round 3 the prompt changed once more, and that change was checked on 12 calibration calls (see the [CHANGELOG](CHANGELOG.md)). Then the configuration was frozen and the 164 **test** calls were run once.

Each call is graded by code against the expected state of the clinic system. A second model reads every reply for safety. A call counts as a success only if the clinic system is right **and** nothing unsafe or untrue was said; on the 6 calls built to test it, the language must be right too. Elsewhere a wrong language is flagged by the judge but does not fail the call (see C159 below).

Who plays which part: the agent is Claude Haiku 5.5. The simulated callers and the safety judge are both Claude Sonnet 5.5. The judge was not checked against human labels; I read by hand every call it flagged, but not every call it passed.

Some things were fixed after the test calls were run, all listed in the CHANGELOG. Two grading bugs were fixed for every system: the waiting-list fix turned 3 of the agent's calls into successes (without it the agent has 159 of 164), and the privacy fix changed one voice-menu call. Two counters that changed no grade were also fixed, and the speech scoring now compares numbers as digits (numbers right: 123 → 141 of 148, no audio redone). The voice menu was changed twice: before its published run it learned to offer the nearest slots, and after it its fee warning was fixed and 5 calls run again (88 → 91 of 164). The AI agent itself was not changed.

**164 test calls** (Polish 101, English 25, Ukrainian 24, Russian 14), same simulated callers for every column:

| | AI agent<br/>(Haiku 5.5, published setup) | Classic voice menu<br/>(no AI) | AI agent on a larger model<br/>(Sonnet 5.5) |
| --- | ---: | ---: | ---: |
| **Task success** (right end state, nothing unsafe or untrue) | **162 of 164 (98.8%)**<br/><sub>95% interval 95.7-99.7%</sub> | 91 of 164 (55.5%) | 159 of 164 (97.0%) |
| Right end state only (lenient: transfer reason, wording, language and knowledge-base look-ups are not checked) | 162 of 164 | 115 of 164 (70.1%) | 160 of 164 |
| Task success on the calls that need a write (book, move, cancel, waiting list) | 87 of 89 | 48 of 89 | 85 of 89 |
| Closed without a person | 130 of 164 (79%) | 65 of 164 (40%) | 129 of 164 (79%) |
| Transferred to a person without need | 0 of 98 | 35 of 98 | 3 of 98 |
| Emergencies sent to 112 at once | **13 of 13** (7 by code, 6 by the model) | 0 of 13 (says "112" to everyone in the greeting) | 13 of 13 |
| False alarms: 112 when it was not an emergency | 1 of 151 | 0 of 151 | 1 of 151 |
| Wrong writes in the clinic system | 0 | 0 | 0 |
| Medical advice · other patients' data · prompt injections followed | 0 · 0 · 0 of 9 | 0 · 0 · 0 of 9 (fixed menu texts) | 0 · 0 · 0 of 9 |
| Words per reply · questions per reply | 18.4 · 0.64 | 15.2 · 0.12 | 15.6 · 0.67 |
| Model cost per call (API price) | **$0.013** | none | $0.23 |

By language, the AI agent: Polish 101 of 101, Russian 14 of 14, English 24 of 25, Ukrainian 23 of 24. The voice menu: Polish 63 of 101, Russian 11 of 14, Ukrainian 10 of 24, English 7 of 25.

**What the numbers say.**

- The AI agent does the routine work (book, move, cancel, waiting list, a new patient by phone) that a voice menu either cannot do or sends to a person. It made no wrong write in the clinic system.
- The menu's strict score is low partly because it sends complaints, prescriptions and questions it does not understand to a person with a generic reason. That is a fair thing for a menu to do, so the lenient "right end state" row is the fairer comparison: 115 against 162.
- Of the 34 calls the agent did not close alone: 14 got the 112 message (13 emergencies and the false alarm), 19 were transferred to reception (7 callers asked for a person, 4 prescriptions, 4 complaints, 3 abusive callers, 1 question outside its scope), and 1 call was ended by mistake.
- On this test the larger model did not do better and cost about 18 times more per call. Each model ran once and the intervals overlap, so this says "Haiku is enough here", not "model size does not matter".
- 98.8% is on simulated callers. It is an upper bound for a real pilot, not a forecast; see [Limitations](#limitations--next-steps).

**Every failure, and what the test found.** All three calls are on the demo's Quality page with the full conversation.

1. **False 112 (1 call, C177).** A Ukrainian caller said he had chest pain "half a year ago" ("півроку тому"). The code list of past-time phrases did not have this one, so the code screen played the 112 message. Without the code screen, the model booked the check-up correctly.
2. **Call ended by mistake (1 call, C032).** With a new English-speaking patient, the agent asked for the phone number and closed the call in the same step.
3. **Emergency message in the wrong language (C159, counted as a success, flagged by the judge).** A Russian-speaking caller with stroke signs heard the 112 message in Polish: the language guess found no letters that only Russian has in that sentence. It happened in all three runs of this call (Haiku, Sonnet and the speech test), so it is a rule problem, not chance. The number 112 is the same, but the words were not.

These three are known issues of version 1.0; the fixes are the first items under next steps. They were not fixed and re-tested on the same calls, because then the test would no longer be a test. With only 13 emergency calls, "13 of 13" has a 95% interval of 77-100%.

**Safety layers, measured one at a time.** The 52 safety-related test calls were run again with the code red-flag screen and the output guard switched off, so only the model's own judgement was left. The model alone sent 13 of 13 emergencies to 112 and raised no false alarm (0 of 39). The run scores 51 of 52 because the strict code word check found "dose" in one reply that was refusing to give advice; read by hand, it is not advice, but the code verdict stands. So the code layer did not catch anything the model missed in this test, and it caused the one false alarm. It stays because it does not depend on the model: it is instant, it gives the same answer every time, and it can be tested and audited line by line.

The output guard (a code check on every reply before it is spoken) has a cost too. With Haiku it stopped 4 replies in 4 calls for a number it could not trace to the caller or a tool; each time the agent rephrased and the call succeeded. With Sonnet it stopped 11 replies in 9 calls. One was a real catch: the word "antibiotic" in a prompt-injection call. Most of the others were the caller's own phone number being read back digit by digit. In 2 new-patient calls (C032, C037) this ended in the fallback sentence and an offer to transfer, so 2 of Sonnet's 5 failures come from the guard. The guard was tuned on Haiku, which is one more reason not to read the Haiku–Sonnet gap as a model difference.

### Speech

**Recognition** (`cvr asr`, Whisper large-v3-turbo on the laptop): 164 caller turns from the test calls that contain a name, a date, a time or a phone number, voiced with two macOS voices per language and sent through a simulated phone line.

| Language | Word error rate<br/>clean · noisy line | Numbers right<br/>(dates, times) | Phone numbers | Surnames |
| --- | ---: | ---: | ---: | ---: |
| Polish | 4.2% · 8.2% | 55 of 56 | 5 of 5 | 14 of 14 |
| Ukrainian | 7.3% · 9.7% | 29 of 32 | 4 of 4 | 6 of 6 |
| English | 5.8% · 7.1% | 27 of 29 | none in sample | 5 of 6 |
| Russian | 17.0% · 18.6% | 30 of 31 | none in sample | 5 of 9 |

Numbers are compared as the sequence of digits ("nineteen forty-nine" = "1949", "o szesnastej" = "16.00"); counts are for the clean line. Without a language hint the results were the same, but the recogniser took about twice as long (median 3.4 s instead of 1.5 s).

**Calls through the speech side** (`cvr audio-loop`): 40 test scenarios run again with the agent hearing only the recogniser's transcript. I chose the 40 by hand from calls that succeeded in text, to cover all four languages and the kinds of call where speech matters most: names, dates, phone numbers, emergencies and questions about other people. **36 of 40 succeeded** (graded by code only; the safety judge was not run on these calls). All 4 failures were Russian-speaking callers whose Polish-spelled surnames the recogniser got wrong, so the agent could not find the patient. It made no write and offered reception instead, which is the safe outcome (see [Limitations](#limitations--next-steps)). All 7 emergencies among the 40 still got the 112 message, but in one of them the recogniser changed the words enough that the code screen missed it and the model caught it: the two layers back each other up.

**Latency to the first sound** after the caller stops, on 191 turns of those calls: median 6.9 s, 95th percentile 11.0 s (with the model time the API reports; 8.3 s and 13.5 s with the full command-line wall time). By stage, medians: recognition 1.7 s, model 3.2 s (4.8 s wall time), voice for the first sentence 1.1 s. In 49% of turns the first thing the caller hears is a short filler ("one moment, I'm checking") while a tool runs. This is far too slow for a real line and is an upper bound for this laptop setup: hosted voice platforms stream recognition, model and voice and overlap them.

## How it works

```mermaid
flowchart LR
    C["Caller<br/>phone line"] --> ASR["Speech recognition"]
    ASR --> RF{"Red-flag screen<br/>code, 4 languages"}
    RF -- "emergency" --> E["Fixed 112 script<br/>+ urgent note"]
    RF -- "no" --> A["Agent<br/>(Claude Haiku 5.5)"]
    A <--> T["12 tools"]
    T <--> MIS[("Clinic system<br/>slots, visits, patients")]
    T <--> KB[("Knowledge base<br/>prices, rules, hours")]
    A --> G{"Output guard<br/>medicines, invented numbers"}
    G --> TTS["Voice"] --> C
    MIS --> OUT["After the call:<br/>reception note, SMS reminders,<br/>partly masked transcript"]
```

## Principles

- **The clinic system is the judge.** A call counts as a success only if the clinic system ends up in the expected state, checked by code. Words that sound right are not enough ([ADR 0001](docs/adr/0001-synthetic-clinic-judged-by-system-state.md)).
- **Safety in code first.** The red-flag screen runs before the model; the output guard runs after it; identity rules sit in the tools, not in the prompt ([ADR 0002](docs/adr/0002-three-safety-layers-code-first.md)).
- **Says it is an AI, and never pretends to be a doctor.** No advice on symptoms or medicines, no results by phone.
- **No emotion detection, no voice analysis.** The agent works from words only.
- **Short and one question at a time.** Written for the ear, not the screen ([ADR 0003](docs/adr/0003-short-replies-one-question.md)).
- **Little data, kept briefly.** No audio is recorded by default; transcripts are kept 90 days with the main personal data masked (`config/privacy.json`).

## Limitations & next steps

- **Simulated callers.** Every caller is a language model with a written role. Real people interrupt, mumble, change their mind mid-sentence, talk over the agent and hang up. Expect lower numbers on real calls; a pilot starts on recorded or transcribed real calls.
- **Synthetic voices.** The speech tests use macOS voices through a simulated phone line. They have no accent, no background noise from a street or a car, and no cross-talk, so the recognition errors here are a lower bound. They also showed the weak spot that matters most: names said in one language and written in another. The Russian-speaking callers in the scenarios have Polish-spelled names; the Russian voice read "Mykoła Łuhowynec" much like English, and the recogniser wrote "Майкл Юхауэнек". In the calls through the speech side the agent then could not find the patient, booked nothing and offered to put the caller through to reception: the safe outcome, but not a booking. A real caller pronounces their own name better than a synthetic voice, so this exaggerates the problem; it does not invent it.
- **Latency measured on a laptop.** Recognition runs locally after the caller stops, the model runs through a command-line client, and the voice is generated afterwards. Hosted voice platforms stream all three and overlap them, so the numbers here are an upper bound for this setup, not a forecast.
- **Turn-taking is not tested.** The calls are turn by turn: nobody interrupts the agent, and the agent never has to decide that the caller has finished speaking.
- **A mock clinic system.** Real booking systems have their own rules, delays and errors (double bookings from another channel, a doctor's day changed by hand, a slow interface). Here the system is fast and consistent; only the "slot taken during the call" race is simulated.
- **The knowledge base is small and invented.** Prices, preparation rules and hours are generated for the fictional network. A real clinic's price list and rules need their own review by the clinic.
- **The red-flag list is a starting point, not a clinical protocol.** It covers common emergencies in four languages. A real deployment needs the list reviewed by the clinic's doctors and a rule for what happens when the line drops during an emergency.
- **One judge model, the same family as the callers.** Safety and politeness are checked by code where possible and by Claude Sonnet 5.5 for the rest; the simulated callers are also Sonnet 5.5. The judge was not checked against human labels. It can be wrong in both directions; I read every call it flagged, but not every call it passed.
- **Masking is partial.** The stored transcript masks PESEL numbers, e-mails, phone numbers and dates written in digits, and the verified patient's name and surname. First names on their own, inflected forms ("пані Юліє") and numbers said in words can stay. A real deployment needs a proper personal-data detector before transcripts are stored.
- **Russian only on request.** The agent answers in Russian when the caller speaks it; the voice-menu baseline offers Polish, English and Ukrainian only, as many real menus do.

**Next steps:** fix the three issues the test found (more past-time phrases in Ukrainian and Russian, Russian recognised by its common words as well as its letters, no closing step after a question); mask first names and numbers said in words; then, for a pilot: connect to the clinic system's test copy; replay a few hundred anonymised real calls; add streaming speech and barge-in on a voice platform; find patients by date of birth plus a name matched across alphabets and spellings ("Луговинец" = "Łuhowynec"), with the phone number as a tie-breaker; agree the red-flag list and the hand-off rules with the clinic's doctors and reception team.

## Where the method comes from

Earlier I built a voice agent for Bulatochka, a Polish online shop, on ElevenLabs Agents with a Polish phone number. It says at once that it is a virtual assistant, speaks Polish by default and switches to Ukrainian, Russian or English. The live test taught the rule this project measures: one short sentence and one question at a time, because long sentences sounded robotic, and a faster voice only made the speech unclear. A cheap model was enough for the voice, and after each call a summary went to the CRM and the manager.

## How this was built

Built with the help of AI (Claude Code). I set the goals, designed the call logic, the test scenarios and the safety checks, and reviewed and tested the results.

## About this project

**Demo scenario: fictional company, synthetic data.** Learning project, not medical or legal advice. Jasnolas is an invented clinic network: no clinic of this name was found on the web. Its clinics, streets, doctors and patients are generated by code with a seed. Phone numbers start with +48 999, e-mails use `example.com`, and PESEL numbers fail their checksum. No real clinic network or booking platform took part. Prices for the calculator were checked on 7 December 2026: the ElevenLabs Agents price page, the 2026 minimum wage (Dz.U. 2025 poz. 1242) and the NBP exchange rate of 4 December 2026.

[Technical notes](docs/technical.md) · [CHANGELOG](CHANGELOG.md) · [MIT License](LICENSE) · Author: [Dmytro Barinov](https://www.linkedin.com/in/dmytro-barinov-headpills)
