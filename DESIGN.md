---
version: alpha
name: PosiNews
colors:
  primary: "#0f6a52"
  background: "#f7f8f6"
  surface: "#edf0ec"
  on-background: "#141816"
  on-surface: "#141816"
  on-primary: "#ffffff"
  secondary: "#4a544e"
  border: "#c9d1ca"
  accent-dark: "#2cc49a"
  surface-dark: "#181e1c"
  background-dark: "#101413"
typography:
  h1:
    fontFamily: Public Sans
    fontSize: 52px
    fontWeight: 800
    lineHeight: 1.06
    letterSpacing: -0.035em
  h2:
    fontFamily: Public Sans
    fontSize: 28px
    fontWeight: 700
    lineHeight: 1.18
    letterSpacing: -0.02em
  h3:
    fontFamily: Public Sans
    fontSize: 18px
    fontWeight: 700
    lineHeight: 1.28
  stat:
    fontFamily: Public Sans
    fontSize: 24px
    fontWeight: 700
    lineHeight: 1.2
  body:
    fontFamily: Public Sans
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: Public Sans
    fontSize: 15px
    fontWeight: 600
    lineHeight: 1.4
  small:
    fontFamily: Public Sans
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.5
  meta:
    fontFamily: Public Sans
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1.45
  caption:
    fontFamily: Public Sans
    fontSize: 12px
    fontWeight: 600
    lineHeight: 1.4
  mono:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1.45
spacing:
  base: 8px
  section: 40px
  gutter: 24px
  container: 1240px
rounded:
  control: 6px
  pill: 999px
  panel: 8px
  bar: 3px
  hairline: 1px
---
# PosiNews

## Overview
PosiNews v2 is a photo-led, calm daily newsroom built on **Civic Signal Spruce**: a neutral stone-white ground (`#f7f8f6`), dark spruce ink (`#141816`), and one calm non-partisan signal green (`#0f6a52`) chosen for relief from crisis-red news sites. Warm cream and terracotta felt like a generic editorial default and leaned close to partisan red; Signal Spruce works equally well in light daytime reading and an optional dark night mode (`#101413` with `#2cc49a` accent and `#091914` text).

The front page reads like a real newspaper rather than a project dashboard: a pure news top nav (`Today`, `Uplifting`, `World`, `Science & Tech`, `Politics`, `Blindspots`, `Sources`), a split photo hero story, a 3-column photo news grid with real RSS photography cached locally as WebP thumbnails, a dedicated uplifting photo strip ("Good news worth your time"), a wire briefing paired with a "Too tired for daily news?" Daily/Weekly brief card, and an explicit finite end-of-edition marker. All interactive lab tools, research, and model cards live cleanly in the bottom 3-column footer band.

## Colors
- **Light mode:** `#f7f8f6` paper ground, `#edf0ec` recessed surface, `#141816` primary ink (16.9:1 contrast), `#4a544e` secondary ink (7.4:1 contrast), `#c9d1ca` hairline rules, `#0f6a52` Signal Spruce accent (`#ffffff` label, 6.5:1 contrast).
- **Dark mode:** `#101413` ground, `#181e1c` surface, `#f1f5f3` primary ink (16.6:1 contrast), `#a4b0aa` secondary ink (8.1:1 contrast), `#2a3430` hairline rules, `#2cc49a` accent (`#091914` label, 9.4:1 contrast).
- **Coverage spectrum (always paired with L / C / R text labels):** Slate `#3d5a80` (left), Stone `#7e8883` (center), Clay `#a6523c` (right). These distinguish positions in charts without bright party-neon primaries.
- **Loaded wording highlight:** Soft clay wash `#f8ede9` with `#7d3624` text (light) or `#35201c` with `#f4b8a8` text (dark).

## Typography
**Public Sans** handles all headings, navigation, controls, and reading prose with sturdy open counters and tabular numerals built for civic information. Emphasis uses weight (`600` to `800`) and color; italics and serif fonts are banned everywhere. **JetBrains Mono** is reserved strictly for real numeric scores, latency tables, probabilities, API payloads, and model version IDs, never for headlines or decorative eyebrows.

## Layout
Cap content width at `1240px` (`92%` on narrow viewports) with `68ch` reading measure on prose pages (`#research`, `#methods`, `#classroom`). Hairline horizontal rules separate stories instead of nested card boxes. On desktop, the finite edition uses a `2.1fr / 1fr` grid with Bright Spots on the right; at `<= 900px` it stacks cleanly into one column. All interactive controls support keyboard navigation and wrap cleanly at `390px` with zero horizontal overflow.

## Elevation & Depth
Flat surface architecture throughout. Depth comes from surface tint shifts (`background` to `surface`) and crisp `1px` rules (`border`), with zero drop shadows, blurs, or glowing halos.

## Shapes
Straight editorial lines paired with `6px` rounded inputs and panels, and full pill radii (`999px`) on the mood dial and primary action buttons.

## Components
- **Mood dial:** Pill group controlling emotional intensity (`Uplifting`, `Balanced`, `Everything`, `Solutions`) with active `aria-current` solid Signal Spruce fill.
- **Story row:** Metadata line (topic, tone, reworded marker), bold clickable headline, 2-line brief excerpt, publisher byline, save bookmark button, and proportional L/C/R coverage bar paired with explicit outlet counts.
- **Summary style tabs:** `Brief`, `Key facts`, `Full` switcher powered by local extractive MMR synthesis.
- **Why this score drawer:** Native `<details>` disclosure showing highlighted loaded terms, calibrated probabilities per head in JetBrains Mono, and uncertainty entropy.
- **Lean interval plot:** One row per general-news outlet, sorted by measured lean: a hairline 95% bootstrap interval, a side-coloured dot (left, centre, right, hollow when unrated) and a dashed panel-median line. Outlets with fewer than 20 recent articles read "Unrated". This is the primary lean view.
- **Two-axis source map:** Responsive inline SVG plotting measured lean relative to the panel median (x) against loaded-language rate (y), labels placed greedily around dots and dropped to a tooltip rather than overlapping, paired with an accessible full data table covering all 39 outlets.
- **Outlet perspective note:** Story pages describe each outlet's measured side and article count; a single headline is never given a political label.
- **End-of-edition marker:** Explicit finite stop block ("You are caught up for today") with links to the daily digest and reading diet.

## Do's and Don'ts
- **Do:** Name every publisher, preserve original headlines alongside calm rewrites, disclose model uncertainty and licensing caveats, keep personal reading data strictly local.
- **Do:** Use real survey figures (`n=97`) and live measured model metrics only.
- **Don't:** Use em dashes, italics, serifs, infinite scroll, engagement streaks, drop-shadow cards, decorative eyebrow labels, or invented testimonials/stats.
- **Don't:** Tell budget = 0 decorative tells (pill buttons are primary functional controls).
