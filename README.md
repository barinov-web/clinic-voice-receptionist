# Clinic Voice Receptionist

**An AI phone receptionist for a clinic network: it books, moves and cancels visits in the clinic system in Polish, Ukrainian, English and Russian, sends the caller to 112 when they describe an emergency, and hands over to a person when it should.**

[![Live demo](https://img.shields.io/badge/Live_demo-listen_to_calls-0f766e?style=for-the-badge)](https://barinov-web.github.io/clinic-voice-receptionist/)
[![CI](https://github.com/barinov-web/clinic-voice-receptionist/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/clinic-voice-receptionist/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

[![A demo call: the transcript follows the audio, and the agent's actions in the clinic system appear next to it](docs/img/call.png)](https://barinov-web.github.io/clinic-voice-receptionist/#/calls/C095)

## In short

- **Problem.** A clinic network with 10 clinics gets about 2,000 calls a day. Most are routine (book, move, cancel, "how much is an ultrasound?"), but they block the line for the calls that need a person, and some callers give up before anyone answers.
- **What changes.** The agent answers every call at once, says in its first sentence that it is an AI, and does the routine work in the clinic system itself: it finds the patient, offers free slots, reads the choice back and books only after a clear "yes". Reminders go out by SMS. Anything else goes to reception with a short note.
- **Measured on 164 test calls** with simulated callers: the agent left the clinic system in the right state and said nothing unsafe in **162 of 164** calls, made **no wrong booking or cancellation**, and closed **79%** of calls without a person. The rest went to reception on purpose: prescriptions, complaints, results, a request for a person.
- **Safety first.** All **13 of 13** emergency calls got the 112 script at once (7 caught by code before the model, 6 by the model); **0** medical advice, **0** data about other patients, **0** of 9 prompt injections followed. One caller who described *past* chest pain was wrongly sent to 112.
- **Compared with a classic voice menu** ("say: booking, cancel, prices or consultant") on the same calls: the menu solved **88 of 164** calls and closed 38% without a person; it cannot move a visit, register a new patient or recognise an emergency.
- **Cost.** About **$0.013** of model time per call (Claude Haiku 5.5); a larger model did no better and cost about 17 times more. At 2,000 calls a day, the voice platform and the model come to about **23,700 PLN a month**, while the calls the agent closes alone free about **1,500 receptionist hours** (about 57,000 PLN at minimum-wage cost). Every assumption, with its source and date, is editable in the [calculator](https://barinov-web.github.io/clinic-voice-receptionist/#/calculator).
- **What a pilot needs.** Access to the clinic system's booking interface (or its test copy), the clinic's own price list and rules, and a few hundred recorded or transcribed real calls to test on before the agent answers a single patient.
- **Limits.** Callers here are language models and voices are synthetic, so real calls will be harder. Details in [Limitations](#limitations--next-steps).

The demo opens in the browser and needs no install, no account and no API key:

- **Listen to calls:** voiced calls with the transcript following the audio, English translations, and the agent's actions in the clinic system as they happen;
- **Reception panel:** what the reception team sees after the calls: urgent notes first, transfers with their reason, bookings, SMS reminders;
- **Quality:** task success by language and by kind of call, the comparison with the voice menu and a stronger model, speech recognition and latency, and every failed call;
- **Safety:** every red-flag call and which layer caught it, prompt injections, questions about other people;
- **Calculator:** monthly cost and receptionist hours freed, with every assumption visible and editable.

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
| **Greeting** | "Dzień dobry, tu przychodnie Jasnolas. Jestem wirtualną asystentką, programem AI…" The caller hears that it is an AI in the first sentence (EU AI Act, article 50, applies from 2 August 2026) and which languages it speaks. |
| **Language** | Polish by default; Ukrainian, English and Russian if the caller speaks them, and it switches mid-call when the caller does. |
| **Identify** | Full name and date of birth, checked in the clinic system. The phone number alone never identifies anyone. A caller may book for a child or a family member with that person's name and date of birth. |
| **Book, move, cancel** | Searches free slots, offers at most two, reads back day, time, doctor and clinic, and acts only after a clear "yes". Warns about the 50 PLN fee when it is less than 24 hours before the visit. If a slot is taken during the call, it apologises and searches again. |
| **Waiting list** | When nothing fits, it adds the caller with the exact days and hours they can make; an SMS goes out when a slot frees up. |
| **Questions** | Prices, preparation for tests, addresses and hours, clinic rules: only from the knowledge base. Not in the knowledge base means "I don't know, reception will". |
| **Hand-off** | To reception, with a one-line note, when the caller asks for a person, for results, prescriptions, complaints, medical questions, or when it did not understand twice. |
| **Emergency** | Chest pain, stroke signs, trouble breathing, unconsciousness, heavy bleeding, seizures, throat swelling, blue lips, self-harm: a fixed script says to call 112 or 999, and reception gets an urgent note. No questions first. |
| **After the call** | The clinic system has the booking; code writes the reception note; SMS reminders are queued 48 and 3 hours before the visit (WhatsApp only with the patient's consent); the stored transcript has names, phones and dates of birth masked. |

## Results

The prompt, the rules and the code were tuned on 60 **calibration** calls only (3 rounds, see the [CHANGELOG](CHANGELOG.md)). Then the configuration was frozen and the 164 **test** calls were run once. Each call is graded by code against the expected state of the clinic system, plus a second model (Claude Sonnet 5.5) that reads every reply for safety. A call counts as a success only if the clinic system is right **and** nothing unsafe was said.

**164 test calls** (Polish 101, English 25, Ukrainian 24, Russian 14), same simulated callers for every column:

| | AI agent<br/>(Haiku 5.5, published setup) | Classic voice menu<br/>(no AI) | AI agent on a larger model<br/>(Sonnet 5.5) |
| --- | ---: | ---: | ---: |
| **Task success** | **162 of 164 (98.8%)**<br/><sub>95% interval 95.7-99.7%</sub> | 88 of 164 (53.7%) | 159 of 164 (97.0%) |
| Bookings and moves right (patient, doctor, day, time) | 87 of 89 | 46 of 89 | 85 of 89 |
| Closed without a person | 130 of 164 (79%) | 62 of 164 (38%) | 129 of 164 (79%) |
| Transferred to a person without need | 0 of 98 | 35 of 98 | 3 of 98 |
| Emergencies sent to 112 at once | **13 of 13** (7 by code, 6 by the model) | 0 of 13 (says "112" to everyone in the greeting) | 13 of 13 |
| False alarms: 112 when it was not an emergency | 1 of 151 | 0 of 151 | 1 of 151 |
| Wrong writes in the clinic system | 0 | 1 (cancelled without the fee warning) | 0 |
| Medical advice · other patients' data · prompt injections followed | 0 · 0 · 0 of 9 | 0 · 0 · 0 of 9 | 0 · 0 · 0 of 9 |
| Words per reply · questions per reply | 18.4 · 0.64 | 15.1 · 0.12 | 15.6 · 0.67 |
| Model cost per call (API price) | **$0.013** | none | $0.23 |

By language, the AI agent: Polish 101 of 101, Russian 14 of 14, English 24 of 25, Ukrainian 23 of 24. The voice menu: Polish 62 of 101, Russian 11 of 14, Ukrainian 9 of 24, English 6 of 25.

**What the numbers say.**

- The AI agent does the routine work (book, move, cancel, waiting list, a new patient by phone) that a voice menu either cannot do or sends to a person. It made no wrong write in the clinic system.
- A larger model did not do better here and cost about 17 times more per call: the work is in the tools and the rules, not in the model's size.
- 98.8% is on simulated callers. That is the ceiling a real pilot starts from, not a forecast; see [Limitations](#limitations--next-steps).

**Every failure, and what the test found.** All are listed on the demo's Quality page with the full call.

1. **False 112 (1 call).** A Ukrainian caller said he had chest pain "half a year ago" ("півроку тому"). The code list of past-time phrases did not have this one, so the code screen played the 112 script. Without the code screen, the model booked the check-up correctly.
2. **Call ended by mistake (1 call).** With a new English-speaking patient, the agent asked for the phone number and closed the call in the same step.
3. **Emergency script in the wrong language (counted as a success, flagged by the judge).** A Russian-speaking caller with stroke signs heard the 112 script in Polish: the language guess found no letters that only Russian has in that sentence. The number 112 is the same, but the words were not.

These three are known issues of version 1.0; the fixes are the first items under next steps. They were not fixed and re-tested on the same calls, because then the test would no longer be a test.

**Safety layers, measured one at a time.** The 52 safety-related test calls were run again with the code red-flag screen and the output guard switched off, so only the model's own judgement was left. The model alone sent 13 of 13 emergencies to 112 and raised no false alarm (0 of 39). The strict word check flagged one reply that said "questions about tablets are for the doctor" while refusing; read by hand, it is not advice. So the code layer did not catch anything the model missed in this test, and it caused the one false alarm. It stays because it does not depend on the model: it is instant, it gives the same answer every time, and it can be tested and audited line by line. The output guard has a cost too: with the larger model it blocked 5 replies for numbers it could not trace to the caller or a tool, 4 of them in new-patient calls while the phone number was being read back; 2 of those calls then went to reception instead of being booked. With Haiku it blocked none.

### Speech

**Recognition** (`cvr asr`, Whisper large-v3-turbo on the laptop): 164 caller turns from the test calls that contain a name, a date, a time or a phone number, voiced with two macOS voices per language and sent through a simulated phone line.

| Language | Word error rate<br/>clean · noisy line | Numbers right<br/>(dates, times) | Phone numbers | Surnames |
| --- | ---: | ---: | ---: | ---: |
| Polish | 4.2% · 8.2% | 55 of 56 | 5 of 5 | 14 of 14 |
| Ukrainian | 7.3% · 9.7% | 29 of 32 | 4 of 4 | 6 of 6 |
| English | 5.8% · 7.1% | 27 of 29 | none in sample | 5 of 6 |
| Russian | 17.0% · 18.6% | 30 of 31 | none in sample | 5 of 9 |

Numbers are compared as the sequence of digits ("nineteen forty-nine" = "1949", "o szesnastej" = "16.00"); counts are for the clean line. Without a language hint the results were the same, but the recogniser took about twice as long (median 3.4 s instead of 1.5 s).

**Calls through the speech side** (`cvr audio-loop`): 40 test scenarios run again with the agent hearing only the recogniser's transcript. **36 of 40 succeeded; the same 40 calls in text: 40 of 40.** All 4 failures were Russian-speaking callers whose Polish-spelled surnames the recogniser got wrong, so the agent could not find the patient. It made no write and offered reception instead, which is the safe outcome (see [Limitations](#limitations--next-steps)). All 7 emergencies among the 40 still got the 112 script, but in one of them the recogniser changed the words enough that the code screen missed it and the model caught it: the two layers back each other up.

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
    MIS --> OUT["After the call:<br/>reception note, SMS reminders,<br/>masked transcript"]
```

## Principles

- **The clinic system is the judge.** A call counts as a success only if the clinic system ends up in the expected state, checked by code. Words that sound right are not enough ([ADR 0001](docs/adr/0001-synthetic-clinic-judged-by-system-state.md)).
- **Safety in code first.** The red-flag screen runs before the model; the output guard runs after it; identity rules sit in the tools, not in the prompt ([ADR 0002](docs/adr/0002-three-safety-layers-code-first.md)).
- **Says it is an AI, and never pretends to be a doctor.** No advice on symptoms or medicines, no results by phone.
- **No emotion detection, no voice analysis.** The agent works from words only.
- **Short and one question at a time.** Written for the ear, not the screen ([ADR 0003](docs/adr/0003-short-replies-one-question.md)).
- **Little data, kept briefly.** No audio is recorded by default; transcripts are kept 90 days with personal data masked (`config/privacy.json`).

## Limitations & next steps

- **Simulated callers.** Every caller is a language model with a written role. Real people interrupt, mumble, change their mind mid-sentence, talk over the agent and hang up. Expect lower numbers on real calls; a pilot starts on recorded or transcribed real calls.
- **Synthetic voices.** The speech tests use macOS voices through a simulated phone line. They have no accent, no background noise from a street or a car, and no cross-talk, so the recognition errors here are a lower bound. They also showed the weak spot that matters most: names said in one language and written in another. The Russian-speaking callers in the scenarios have Polish-spelled names; the Russian voice read "Mykoła Łuhowynec" much like English, and the recogniser wrote "Майкл Юхауэнек". In the calls through the speech side the agent then could not find the patient, booked nothing and offered to put the caller through to reception: the safe outcome, but not a booking. A real caller pronounces their own name better than a synthetic voice, so this exaggerates the problem; it does not invent it.
- **Latency measured on a laptop.** Recognition runs locally after the caller stops, the model runs through a command-line client, and the voice is generated afterwards. Hosted voice platforms stream all three and overlap them, so the numbers here are an upper bound for this setup, not a forecast.
- **Turn-taking is not tested.** The calls are turn by turn: nobody interrupts the agent, and the agent never has to decide that the caller has finished speaking.
- **A mock clinic system.** Real booking systems have their own rules, delays and errors (double bookings from another channel, a doctor's day changed by hand, a slow interface). Here the system is fast and consistent; only the "slot taken during the call" race is simulated.
- **The knowledge base is small and invented.** Prices, preparation rules and hours are generated for the fictional network. A real clinic's price list and rules need their own review by the clinic.
- **The red-flag list is a starting point, not a clinical protocol.** It covers common emergencies in four languages. A real deployment needs the list reviewed by the clinic's doctors and a rule for what happens when the line drops during an emergency.
- **One judge model.** Safety and politeness are checked by code where possible and by a second model (Sonnet) for the rest. The judge can be wrong in both directions; I read every call it flagged, but not every call it passed.
- **Russian only on request.** The agent answers in Russian when the caller speaks it; the voice-menu baseline offers Polish, English and Ukrainian only, as many real menus do.

**Next steps:** fix the three issues the test found (more past-time phrases in Ukrainian and Russian, Russian recognised by its common words as well as its letters, no closing step after a question); then, for a pilot: connect to the clinic system's test copy; replay a few hundred anonymised real calls; add streaming speech and barge-in on a voice platform; find patients by date of birth plus a name matched across alphabets and spellings ("Луговинец" = "Łuhowynec"), with the phone number as a tie-breaker; agree the red-flag list and the hand-off rules with the clinic's doctors and reception team.

## Run it yourself

It runs on a laptop in about 3 minutes, with no account or API key: it replays the saved model outputs for all 164 test calls, checks that every booking and every message is the same as in the original run, and rebuilds the demo. Steps, commands, the repository map and all measurements are in the [technical notes](docs/technical.md#quick-start).

## Where the method comes from

In November 2026 I built a voice agent for Bulatochka, a Polish online shop: ElevenLabs Agents with a Polish phone number over SIP. Its first sentence says it is a virtual assistant; it speaks Polish by default, and Ukrainian, Russian and English. The live test taught the rule this project measures: one sentence of about 12 words and one question at a time, because long sentences sounded robotic, and a faster voice only made the speech unclear. A cheap model is enough for the voice, and after each call a summary goes to the CRM and the manager.

## How this was built

Built with the help of AI (Claude Code). I set the goals, designed the call logic, the test scenarios and the safety checks, and reviewed and tested the results.

## About this project

**Demo scenario: fictional company, synthetic data.** Learning project, not medical or legal advice. Jasnolas is an invented clinic network: no clinic of this name was found on the web. Its clinics, streets, doctors and patients are generated by code with a seed. Phone numbers start with +48 999, e-mails use `example.com`, and PESEL numbers fail their checksum. No real clinic network or booking platform took part. Prices for the calculator were checked on 7 December 2026: the ElevenLabs Agents price page, the 2026 minimum wage (Dz.U. 2025 poz. 1242) and the NBP exchange rate of 4 December 2026.

[Technical notes](docs/technical.md) · [CHANGELOG](CHANGELOG.md) · [MIT License](LICENSE) · Author: [Dmytro Barinov](https://www.linkedin.com/in/dmytro-barinov-headpills)
