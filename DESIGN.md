# Falç — Design system

Falç is a Catalan overlay app that fact-checks reels while you scroll. It listens to each claim and compares it with a fact base and a fact search engine. Then it shows a verdict on top of the video.

This file describes the brand and the interface. The source design is the `Falç — Brand Kit` board in `Brand/ambar-design-system.pen`. Tokens are in `Brand/tokens/`, and exported assets are in `Brand/logo/`, `Brand/app-icon/` and `Brand/graphics/`.

---

## 1. Idea

The **falç** (sickle) is a Catalan harvest tool and a national symbol. Its name also sounds like "fals" (false). Standing upright, the sickle looks like a **question mark**: the blade is the hook, the wooden handle is the stem, and the dot is the end of the question.

The slogan is: **"Abans de creure-t'ho, passa-ho per la falç."** ("Before you believe it, run it past the sickle.")

---

## 2. Logo

### Parts

| Asset | What it is | Files |
|---|---|---|
| Symbol | The upright sickle as a question mark: blade, steel neck and ring, wooden handle, dot. | `logo/symbol/` |
| Wordmark | "fal" in Ciutadella Bold. The sickle, flipped and turned 28°, forms the **ç**: the blade is the c and the handle is the cedilla. | `logo/wordmark/` |

Each comes in four versions:

| File suffix | Use |
|---|---|
| `-on-light` | On paper, white or light colours. Ink blade and text, wooden handle and dot. |
| `-on-dark` | On Ampolla, ink or dark colours. White blade and text, wooden handle and dot. |
| `-nodot` | No dot. The handle gets longer. Use it at small sizes, or when the question mark should be quieter. |

All logo files are vector outlines. They don't need the font to be installed.

### Rules

- **Clear space:** keep empty space around the logo equal to three times the height of the dot.
- **Minimum size:** symbol with dot, 24 px tall. Below 24 px, use the `-nodot` version. Wordmark, 80 px wide.
- **Handle colour:** wood (`#C8742A`). On wood or red backgrounds, the handle and dot turn ink (`#141414`).
- **Don't:** rotate the symbol, recolour the blade, stretch it, add effects, or retype the wordmark in a font.

---

## 3. Colour

### Core

| Name | Hex | Role |
|---|---|---|
| Paper | `#F6F5F1` | Main background |
| Ampolla | `#173F33` | Signature colour, primary buttons, dark surfaces |
| Tinta (ink) | `#141414` | Text |
| Fusta (wood) | `#C8742A` | Accent, the logo handle, highlights |

### Support

| Name | Hex | Role |
|---|---|---|
| Ampolla 2 | `#2F6B55` | Hover states, charts, dots on green |
| Ampolla 3 | `#0E2A21` | Deep surfaces, the footer |
| Sàlvia clar | `#D3E2D8` | Tints |
| Fusta clara | `#E9A866` | Highlights on dark backgrounds |
| Fusta fosca | `#8C4D17` | Darker wood |
| Paper 2 | `#EFEEE9` | Panels, sidebars |
| Línia | `#E2E0DA` | Borders, dividers |
| Gris | `#6B6A66` | Secondary text |

### Verdict colours

Use these only for verdicts.

| Verdict | Label | On light | On video |
|---|---|---|---|
| False | FALS | `#E5484D` | `#E5484D` |
| Misleading | ENGANYÓS | `#E08A1E` | `#F0A23B` |
| True | CERT | `#2E9E6E` | `#35B37E` |
| Missing context | FALTA CONTEXT | `#5B74E8` | — |
| Checking | VERIFICANT… | `#6B6A66` | — |

---

## 4. Typography

| Role | Typeface | Use |
|---|---|---|
| Display | **Ciutadella Bold** | Wordmark, headlines, verdict titles. Always tight letter spacing. |
| Interface | **Aribau Grotesk** Regular, Medium, Bold | Body text, labels, UI, data |

| Token | Size / line height | Letter spacing | Font |
|---|---|---|---|
| Display | 88 / 90 | −3 | Ciutadella Bold |
| H1 | 56 / 60 | −1.8 | Ciutadella Bold |
| H2 | 32 / 36 | −0.8 | Ciutadella Bold |
| Body L | 18 / 28 | 0 | Aribau Regular |
| Body | 15 / 22 | 0 | Aribau Regular |
| Label | 11 / 14 | +1.2, uppercase | Aribau Bold |

> **Licence:** the installed fonts are **TRIAL** versions (`CiutadellaTRIAL`, `AribauGroteskTRIAL`). Buy the commercial licences before you publish anything.

---

## 5. Spacing and radius

- **Spacing scale:** 4, 8, 12, 16, 24, 32, 48 px.
- **Radius:** S 8, button 10, M 14, L 20, XL 28, pill 999.

---

## 6. Graphic system

Everything is built from one **dot grid**.

| Graphic | Meaning | Files |
|---|---|---|
| Halftone wave | An image you can't fully trust until it is checked. Use it for hero and CTA backgrounds and edges, in Ampolla on paper. | `graphics/*halftone-wave*` |
| Dot waveform | A reel being listened to. The part already heard is in colour, the part still to come is faded, and a wood playhead sits between them. | `graphics/*dot-waveform*` |
| Halftone falç | The symbol drawn in dots, for posters and stickers. | Brand Kit board, section 04 |

Don't use gradient "flame" bars. The dot waveform replaced them.

---

## 7. Icons

- **App icon:** the upright symbol in white on Ampolla. The masters are square, and the operating system rounds the corners. Below 60 px, use the no-dot symbol.
  - `app-icon/ios/`: 1024, 180, 167, 152, 120, 87, 80, 76, 60, 58, 40, 29 px.
  - `app-icon/android/`: 512, 192, 144, 96, 72, 48 px.
  - `app-icon/previews/`: rounded previews on Ampolla, Paper, Tinta and Fusta.
- **Interface icons:** [Lucide](https://lucide.dev), 2 px stroke, in ink. Verdict colours go only on verdict icons: `circle-x` for Fals, `triangle-alert` for Enganyós, `circle-check` for Cert, `info` for Falta context.

---

## 8. Components

These are the reusable components in the `.pen` file, all named "Kit /":

| Component | Notes |
|---|---|
| `Kit / Button` | Primary (Ampolla), secondary (white with a line), accent (wood), dark (ink). Radius 10, padding 13 × 20, Aribau Medium 15. |
| `Kit / Verdict Chip` | Tint background, colour dot and label (Aribau Bold 11, uppercase). Radius 6. |
| `Kit / Verdict Banner` | The banner on top of video: dark glass, a 2 px border in the verdict colour, a traffic light, a one-line verdict and a short correction. |
| `Kit / Falç Pill` | The top-left tag on video: symbol, "falç", status dot and text, count badge. |
| `Kit / Claim Caption` | Native-style subtitles: bold white text with a soft shadow. Only the flagged words get a highlight in the verdict colour. |
| `Kit / Source Row` | Icon, source name and detail, chevron. |
| `Kit / Verify Field` | Paste a link or type a claim, with a primary button. |
| `Kit / Stat`, `Kit / Toggle`, `Kit / Tab Bar` | Supporting UI. |
| `Logo / Symbol`, `Logo / Wordmark` | The logo components (tone: dark or light, dot: yes or no). |

---

## 9. The overlay on a reel

The overlay always has the same parts, from top to bottom:

1. **Falç tag:** the symbol, "falç", the status ("actiu") and a count of checks.
2. **Verdict banner:** the traffic light (red, amber or green), the verdict in one line (for example "No t'ho creguis · Fals") and the correct fact with its source.
3. **The reel itself:** the side buttons, the account and the caption stay native.
4. **Claim caption:** the sentence heard in the video, with the flagged words highlighted.

Tapping the banner opens the full check: what was said, what the data says, the sources, and Share or Report.

---

## 10. Voice

- Catalan first. Short, direct sentences.
- State the fact. Don't lecture: Falç says what the data says and where it comes from.
- Verdict titles follow this pattern: *"No t'ho creguis · Fals"* (don't believe it, false), *"Compte · Enganyós"* (careful, misleading), *"Pots creure-t'ho · Cert"* (you can believe it, true).

---

## 11. Files

```
DESIGN.md
Brand/
├── tokens/        tokens.json, tokens.css
├── logo/
│   ├── symbol/    svg + png @4x, on-light / on-dark, with or without dot
│   └── wordmark/  svg + png @4x, on-light / on-dark, with or without dot
├── app-icon/      ios/, android/, previews/
└── graphics/      halftone waves and dot waveform, svg + png @3x
```
