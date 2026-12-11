# Product context

## Name

The brand is Falç (the meme spelling, what users see); the code name is `fals` for files, types,
targets and identifiers; the domain is fals.cat. The iOS bundle ids keep `com.ainahack.ambar` on
purpose so TestFlight and App Store Connect keep working.


A smartphone fact-checker for Catalan content, for both viewers and creators.

## Planned surfaces

- **Background bubble:** While someone scrolls Instagram or TikTok, a small bubble shows a traffic-light verdict. Tapping it shows the claim and a short reason for the verdict, including why the claim is wrong when it is contradicted.
- **Studio:** Before publishing, creators paste a script or record audio. Studio shows a verdict and reason for each claim and suggests a rewrite where the script needs correction.

## Verdicts

- **Green:** The evidence supports the claim.
- **Amber:** The evidence does not give a clear verdict.
- **Red:** The evidence contradicts the claim.

## Shared fact engine (planned)

Capture video and audio in the background or take a script or recording in Studio. Transcribe audio with speech-to-text; pasted text starts at claim extraction. Extract claims with the LLM, look up evidence in the targeted dataset, then return a verdict and short reason for each claim, plus a suggested rewrite in Studio where needed.

Phones stream to the server through [the live protocol](LIVE_PROTOCOL.md); the server decides what they show.

Use ElevenLabs for speech-to-text and incorporate the Catalan Whisper model from Projecte AINA. Benchmark AINA's Catalan models.

## Ownership

| Area | Directory or module | Ownership |
| --- | --- | --- |
| Background Instagram video and audio capture | `android/` (existing Instagram watcher; capture planned) | Laia (`laiamp`) |
| iOS fact-check mode, Studio and Live Activity | `ios/` (device verification pending) | Lluc (`Lluc24`) |
| Fact engine: LLM, speech-to-text, evidence data sources | `backend/src/app/` (fact engine planned) | Lluc (`Lluc24`) |
| Studio and background bubble UI | `frontend/` (Studio UI planned), `android/` (bubble UI planned) | Shared frontend work |
| Shared contracts | [`docs/LIVE_PROTOCOL.md`](LIVE_PROTOCOL.md), `backend/src/app/domain.py` (planned), `frontend/src/api.ts`, `supabase/migrations/` | See [Contributing](../CONTRIBUTING.md) |

Teammates without a fixed area yet: `Miquel44`, `baltimira`, `miquelgonzalezDev`.

## Glossary

- **Claim:** A factual statement extracted from a transcript or script that can be checked.
- **Verdict:** The green, amber or red judgment for a claim.
- **Evidence:** Information from the targeted dataset used to assess a claim.
- **FactCheck:** The result for one claim: its evidence, verdict and reason, and a suggested rewrite in Studio where needed.
