# Falç landing page — build kit

This folder has everything needed to build the Falç landing page in one pass: React, Vite, TypeScript and Tailwind v4, the stack in `frontend/`. The design source is the `Falç — Brand Kit` board, section 09, in `Brand/ambar-design-system.pen`.

| File | What it is |
|---|---|
| `LANDING.md` | This spec: the sections, layout, components and a ready-made prompt for a coding agent |
| `copy.json` | All the landing text, by section, taken from the design |
| `landing-reference.html` | An HTML and Tailwind export of the design. Open it in a browser to see the page. Use it as a visual reference only, not as code to copy. |
| `../tokens/tailwind.css` | Tailwind v4 `@theme` block: colours, fonts, radius, shadows |
| `../DESIGN.md` (repo root) | The full brand system |

---

## One-shot prompt

Paste this into a coding agent from the repo root:

> Build the Falç landing page in `frontend/` as one React page, `src/Landing.tsx`, plus small typed components in the same folder. Follow `frontend/AGENTS.md`.
> - Theme: import `Brand/tokens/tailwind.css` after `@import "tailwindcss";`. Use only these tokens: `bg-paper`, `text-ink`, `bg-ampolla`, `text-fusta`, `font-display`, `font-ui`, `rounded-card` and the others in that file.
> - Text: read all text from `Brand/landing/copy.json`. Don't write any text yourself.
> - Assets: use the SVGs listed under "Assets" in `Brand/landing/LANDING.md`. Import them; don't redraw them.
> - Layout: follow the "Sections" list in `Brand/landing/LANDING.md`, in order. Use `Brand/landing/landing-reference.html` as the visual reference.
> - Width: content is 1408 px wide inside 56 px side padding. Below 768 px, stack every row into one column.
> - Accessibility: semantic landmarks (`header`, `main`, `section`, `footer`), one `h1`, buttons as `<a>` or `<button>`, and the FAQ as a `<details>` list.

---

## Global rules

- **Page:** `bg-paper text-ink font-ui`. Max content width 1408 px, side padding 56 px.
- **Section rhythm:** 120 px vertical padding. Each section header has an eyebrow (`font-ui`, 13 px, bold, letter spacing 1.5 px, uppercase, `text-fusta`) above a title (`font-display`, 60/61 px, bold, letter spacing −2 px).
- **Cards:** white background, 1 px `border-line`, `rounded-card` (16 px) or 24 px for large cards.
- **Primary button:** `bg-ampolla text-white rounded-button`, padding 13 × 20, Aribau Medium 15, with a 16 px Lucide icon. **Secondary button:** white with a 1 px `border-line`.
- **Verdict colours** only for verdicts: `fals`, `enganyos`, `cert`, `context`.
- **Dark glass** (`bg-glass`) only where something sits on top of video, or for the hero claim cards.
- **Icons:** `lucide-react`, 2 px stroke.

---

## Sections

1. **Nav:** padding 22 × 56. On the left, the wordmark (`logo/wordmark/svg/falc-wordmark-on-light.svg`, 40 px tall). On the right, four 15 px links and a primary button (`download` icon).
2. **Hero:** 1040 px tall, centred, `overflow-hidden`, top padding 150 px.
   - **h1:** "És fals" in `font-display` at 230 px, line height 0.82, letter spacing −10 px. It is followed by `logo/question-mark/falc-question-mark-bold.svg`, 170 px tall, with its dot on the text baseline and a 16 px gap. The falç is the question mark.
   - **Slogan:** `font-display`, 40 px, letter spacing −1.2 px, centred, max width 900 px.
   - **Description:** 18/27 px, `text-grey`, max width 560 px.
   - **Buttons:** primary and secondary, 12 px gap.
   - **Background:** `graphics/svg/falc-halftone-wave-hero.svg` absolutely positioned at the bottom (y 620, full width) in Ampolla.
   - **Claim cards:** three absolutely positioned cards over the dots, at (96, 770) rotated 2°, (560, 860) rotated −1.5°, and (960, 745) rotated −2.5°. See "Claim card" below.
3. **Stats band:** `bg-ampolla`, padding 48 × 56. Four equal columns with 1 px `white/15` dividers. Value: `font-display` 52 px white, and the "3 s" value is `text-fusta-light`. Label: 15 px, `white/70`.
4. **How it works:** header, then three equal white cards. Each card has a 220 px visual area on top:
   1. The dot waveform on Ampolla.
   2. Two source rows on paper.
   3. A dark verdict banner.

   Below the visual: the number (`text-fusta`), the title (`font-display` 30 px) and the text.
5. **Verdicts:** `bg-ampolla`, with a two-column row. Left: the header (white title, `text-fusta-light` eyebrow) and the text. Right: a stack of three verdict banners, 420 px wide. `graphics/svg/falc-halftone-corner.svg` sits in the top-right corner, in Ampolla 2.
6. **Fact base:** header, then two equal cards.
   - **Left card, white:** a database icon, "Base de fets" and three source rows.
   - **Right card, `bg-ampolla`:** a search icon, "Cercador de fets", the verify field (white, with a primary button) and a result box (`white/8`) with a `fals` chip.
7. **Desktop:** `bg-paper-2`. The header, then a screenshot of the desktop app window, 760 px tall, with radius 16 and a soft shadow.
8. **FAQ:** two columns. Left, 420 px: the header and text. Right: the list, with a top border and a 1 px `border-line` under each item. Each question is `font-display` 24 px, with a 36 px round toggle: plus on white when closed, minus on Ampolla when open.
9. **Final CTA:** 620 px tall, centred, `overflow-hidden`.
   - The upright symbol, `logo/symbol/svg/falc-symbol-on-light.svg`, 80 px tall.
   - The title, `font-display` 72 px, max width 900 px.
   - Three ink store buttons, App Store, Google Play and Mac i Windows, using the `apple`, `play` and `monitor` icons.
   - `graphics/svg/falc-halftone-wave-cta.svg` at the bottom.
10. **Footer:** `bg-ampolla-3`, padding 72 × 56 × 40. The wordmark on dark at 56 px, the tagline, then three link columns with `text-fusta-light` titles and `white/80` links. A copyright line below a `white/12` border.

---

## Components

| Component | Spec |
|---|---|
| Claim card (hero) | `bg-glass rounded-card`, padding 14 × 18, `shadow-float`. Top row: the symbol at 17 px, "falç" (`font-display` 13 px, white) and a chip (verdict colour at 20% opacity, a 6 px dot, an 11 px bold label). Line: Aribau Bold 18 px white. The flagged words sit in a box filled with the verdict colour, radius 4, padding 0 × 5. |
| Verdict banner | `bg-glass rounded-card`, 2 px border in the verdict colour, padding 12 × 14. A traffic light (black pill with three 9 px dots, only the active one lit), a title (14 px bold, verdict colour), a line of text (12.5 px, `white/85`) and a chevron. |
| Source row | `bg-paper` (white inside paper cards), radius 12, padding 14. An 18 px Ampolla icon, a title (14 px medium) and detail text (12 px grey), plus a chevron. |
| Verdict chip | Verdict colour at 12% opacity, radius 6, padding 5 × 10, a 7 px dot and an 11 px bold uppercase label. |
| Falç pill (app overlay) | `bg-glass`, fully rounded, the symbol, "falç", and a pixel light from `graphics/pixel-light/`. When open, it shows `graphics/semaphore/` and the verdict label. Pulse frames are in `graphics/pixel-pulse/`, 120 ms apart. |

---

## Assets

| Use | File |
|---|---|
| Nav and footer wordmark | `logo/wordmark/svg/falc-wordmark-on-light.svg`, `…-on-dark.svg` |
| Hero question mark | `logo/question-mark/falc-question-mark-bold.svg` |
| Final CTA symbol | `logo/symbol/svg/falc-symbol-on-light.svg` |
| Hero dots | `graphics/svg/falc-halftone-wave-hero.svg` |
| Verdicts corner dots | `graphics/svg/falc-halftone-corner.svg` |
| Final CTA dots | `graphics/svg/falc-halftone-wave-cta.svg` |
| Step 01 visual | `graphics/svg/falc-dot-waveform.svg` |
| Overlay light, traffic light and pulse | `graphics/pixel-light/`, `graphics/semaphore/`, `graphics/pixel-pulse/` |
| Slash trail (app motion) | `graphics/svg/falc-slash-trail.svg` |

All paths are relative to `Brand/`.

---

## Fonts

The design uses Ciutadella (display) and Aribau Grotesk (UI). The files on the design machine are **TRIAL** versions, and trial fonts can't be used on a website. Buy the webfont licences, then add `@font-face` rules with the family names `Ciutadella` and `Aribau Grotesk`, which are the names `tailwind.css` uses. Until then, the page falls back to `system-ui`.
