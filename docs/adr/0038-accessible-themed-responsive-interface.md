# 0038. Interface standard: WCAG 2.2 AA, light and dark themes, responsive layout

- Status: Accepted
- Date: 2026-12-10

## Context

The web app ([0032](0032-web-app-served-by-the-api.md)) must be fully ADA compliant, support dark and light modes, and be fully responsive.

"ADA compliant" needs a test that can be run:

- The ADA names no technical standard for private websites. The Department of Justice's guidance of March 2022 says it "does not have a regulation setting out detailed standards" and points to WCAG and the Section 508 standards as helpful guidance.
- The one federal ADA web standard is in the Title II rule of 2024, for state and local governments: WCAG 2.1 Level AA. Its compliance dates were extended in April 2026 to April 2027 and April 2028.
- WCAG 2.2 is the current W3C Recommendation. W3C states that content conforming to 2.2 also conforms to 2.1 and 2.0.
- WCAG 3.0 is a working draft and cannot be a target.

Whether the ADA applies to this project at all is a legal question this ADR does not answer. The standard is adopted either way.

The app is used in the field: on a phone, in sunlight or at night, sometimes with one hand, sometimes with no signal. People with disabilities are over-represented among those most at risk in an emergency.

## Decision

**One interface standard, applied from the first screen.** It is not a later phase.

**Accessibility: conform to WCAG 2.2 Level AA.** This is the project's definition of "ADA compliant".

| Area | Rule | Criterion |
| --- | --- | --- |
| Structure | Semantic HTML first; ARIA only where HTML has no element | 1.3.1, 4.1.2 |
| Keyboard | Everything works by keyboard, focus is always visible and never hidden | 2.1.1, 2.4.7, 2.4.11 |
| Contrast | 4.5:1 for text, 3:1 for large text, 3:1 for controls and graphics | 1.4.3, 1.4.11 |
| Colour | Never the only carrier of meaning. A verdict has a word and an icon as well | 1.4.1 |
| Progress | Run progress and results are announced without moving focus | 4.1.3 |
| Motion | Reduced-motion preference is honoured | 2.3.3 (AAA, adopted) |
| Targets | At least 24 by 24 CSS pixels; 44 where space allows | 2.5.8 |
| Dragging | Nothing needs a drag. A place is marked with a crosshair and a button ([0036](0036-maps-maplibre-and-pmtiles.md)) | 2.5.7 |
| Voice | Never the only way in or out ([0035](0035-speech-whisper-and-kokoro-in-each-cluster.md)) | 1.1.1, 1.2.1 |
| Map | Everything on the map is also in text and tables ([0036](0036-maps-maplibre-and-pmtiles.md)) | 1.1.1 |
| Downloads | The PDF is tagged to PDF/UA ([0037](0037-downloads-and-offline-pack.md)) | |

**Themes: light and dark, from one set of design tokens.**

- Colours, spacing and type sizes are named tokens. Components use tokens, never raw values.
- The first visit follows the system setting (`prefers-color-scheme`). A toggle overrides it and is remembered on the device.
- Both themes meet the contrast rules. So does the map in each style.
- `prefers-contrast` and `forced-colors` are respected: the app does not fight a user's high-contrast setting.
- Print and the PDF always use the light theme.

**Layout: responsive by design, mobile first.**

- One fluid layout from 320 CSS pixels wide, with no sideways scrolling (1.4.10). The map is the stated exception and is given its own scrolling region.
- Usable at 200% text size (1.4.4) and with the user's text spacing (1.4.12).
- Works in portrait and landscape (1.3.4).
- On narrow screens the briefing comes first and the map below it. On wide screens they sit side by side.
- Layout responds to the space a component has, not to named devices.

**An accessibility statement is published in the app.** It says which standard is targeted, what was tested and when, what is known not to conform, and how to report a barrier.

**It is checked** ([0040](0040-evaluation-scenarios-and-policy-tests.md)): an automated scan of every screen in both themes at three widths, and a manual checklist before each release. The scan is axe-core, run by Playwright in Chromium and WebKit at 320, 768 and 1280 CSS pixels, in `scripts/check.sh`. The checklist is `docs/accessibility-checklist.md`, and covers what a scan cannot: keyboard order, a screen reader, zoom and text spacing, and the PDF.

## Consequences

- Accessibility, theming and layout share one token system and one test rig, so each new screen gets all three.
- The text equivalent of the map is extra work on every feature that draws something.
- Automated scans find only part of the problems. Deque's study of its own audits found 57% of issues by volume. The manual checklist is not optional.
- Conformance to WCAG is not a legal finding of ADA compliance. The statement must not claim one.

## Decided against

- **WCAG 2.1 AA, the level the Title II rule names.** 2.2 includes it and adds criteria that matter on phones, such as target size and focus not obscured.
- **Level AAA throughout.** W3C itself does not recommend it as a general policy, because some content cannot meet every AAA criterion. Single AAA criteria are adopted where cheap, as with reduced motion.
- **An accessibility overlay or widget.** They do not make a page conform, and they interfere with assistive technology.
- **A separate mobile site, or a separate accessible version.** Two things to keep equal, and the second one never is.
- **Dark theme only, or light only.** One is unreadable in sunlight, the other at night.

## Open questions

- Whether to commission an outside audit before the app is opened to the public. Our own checks are not independent.
- How far keyboard and screen reader control of the map itself can go. The text equivalent is the guarantee; the map is best effort.
- A high-contrast third theme, beyond respecting the system setting.

## References

- W3C: Web Content Accessibility Guidelines 2.2; "What's New in WCAG 2.2"; Media Queries Level 5
- ada.gov: "Guidance on Web Accessibility and the ADA" (March 2022); the Title II web rule fact sheet and the 2026 interim final rule
- Deque: "Automated Testing Study Identifies 57 Percent of Digital Accessibility Issues" (2021)
- [0032](0032-web-app-served-by-the-api.md), [0035](0035-speech-whisper-and-kokoro-in-each-cluster.md), [0036](0036-maps-maplibre-and-pmtiles.md), [0037](0037-downloads-and-offline-pack.md), [0040](0040-evaluation-scenarios-and-policy-tests.md)
