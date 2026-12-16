# The manual accessibility checklist

A person runs this before each release ([0038](adr/0038-accessible-themed-responsive-interface.md), [0040](adr/0040-evaluation-scenarios-and-policy-tests.md)). `scripts/check.sh` scans every screen with axe-core, and a scan finds only part of the problems. This list covers what it cannot: the order of focus, what a screen reader says, zoom and text spacing, motion, forced colours, the PDF, and the app with no connection.

It is an explanation and a form to fill in, not a decision. The standard is WCAG 2.2 AA, with reduced motion as well.

## Before you start

Allow about 45 minutes. You need a Mac with Safari and Chrome, and a run of the app with a model ([app/README.md](../app/README.md)). Build the app first, in `web/`: `npm ci`, then `npm run build`. Open it at `http://127.0.0.1:8000`.

Parts 4 to 7 can be done with no service and no model. In `web/`, `npm run preview` serves the app, and `web/tests/fixtures/pack.zip` is a pack to open. Its briefing is invented and out of date.

Mark each line **pass**, **fail** or **not done**, and write what happened for each fail. A line not done is not a pass. A fail becomes an issue, and is listed under "Known limits" on the Accessibility screen until it is fixed.

## 1. Keyboard only

Put the mouse away. In Safari, turn on "Press Tab to highlight each item on a webpage" in its advanced settings.

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 1.1 | On Check a plan, press Tab once, then Enter | The link to skip to the content appears, and focus moves past the header | 2.4.1 |
| 1.2 | Tab through every screen | Focus is always visible, never hidden under anything, and follows the order things are read | 2.4.3, 2.4.7, 2.4.11 |
| 1.3 | Ask for a briefing, and confirm the plan | Every place is marked with the arrow keys and the button alone. Each can also be typed | 2.1.1, 2.5.7 |
| 1.4 | Move into the map and out again | Tab leaves the map. Nothing traps the keyboard | 2.1.2 |
| 1.5 | Confirm a plan with a place missing | Focus goes to the list of what is missing | 3.3.1 |
| 1.6 | Make a pack and download it | Focus stays on the one button while its words change | 2.4.3 |
| 1.7 | Save a briefing, open it from Saved briefings, delete it | Focus lands somewhere sensible each time, never at the top of nothing | 2.4.3 |
| 1.8 | Open a pack | The file is chosen by keyboard, and focus stays on the button | 2.1.1 |

## 2. Screen reader

VoiceOver with Safari: Command-F5 turns it on and off.

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 2.1 | Move between screens by the menu | The new screen's heading is said | 2.4.2, 4.1.3 |
| 2.2 | Follow a run without touching anything | Each step is said as it finishes, without moving focus and without repeating the list | 4.1.3 |
| 2.3 | Read a briefing from the top | Out of date, when it applies, is said before the verdict. The verdict is a word, not a colour or "image" | 1.1.1, 1.4.1 |
| 2.4 | List the headings (Control-Option-U) | They alone tell what the briefing holds, with no level skipped | 1.3.1 |
| 2.5 | Read the findings table by cell | Each cell is said with its column | 1.3.1 |
| 2.6 | Skip the map, and read the page | Every route, finding, gap and emergency point on the map was said in words | 1.1.1 |
| 2.7 | Open a pack | That it is open is said, and that it is out of date. "Not in this pack" is found before the verdict | 4.1.3 |
| 2.8 | Open a file that is not a pack | The reason is said at once | 4.1.3 |

## 3. Zoom and text

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 3.1 | Zoom each screen to 200% | Nothing is cut off or overlaps | 1.4.4 |
| 3.2 | At a window 1280 pixels wide, zoom to 400% | One column, and no scrolling sideways but for the map | 1.4.10 |
| 3.3 | Set line height 1.5, paragraph space 2, letter space 0.12 and word space 0.16 times the text size, with a text-spacing bookmarklet | Nothing is cut off or overlaps | 1.4.12 |
| 3.4 | Turn a phone, or a narrow window, on its side | Everything is still there | 1.3.4 |

## 4. Themes, contrast and motion

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 4.1 | Change the theme on a briefing with its map open | The map follows, and its names can be read on every ground | 1.4.3, 1.4.11 |
| 4.2 | In Chrome's developer tools, Rendering, emulate `forced-colors: active` | The verdict, the buttons, the focus ring and the map's crosshair can all be seen | 1.4.11 |
| 4.3 | Emulate achromatopsia in the same place | Severities and routes can be told apart by pattern and word | 1.4.1 |
| 4.4 | Turn on Reduce motion in the system settings, and mark a place | The map jumps and does not glide | 2.3.3 |

## 5. The PDF

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 5.1 | Run veraPDF on a pack's PDF ([app/README.md](../app/README.md)) | It passes PDF/UA-1 | 0037 |
| 5.2 | Read it with VoiceOver in Preview | The order is right, the tables read by cell, and the map has words in its place | 1.3.2 |
| 5.3 | Print the emergency plan's page in black and white | It stands alone and can be read | 0037 |

## 6. Installed, with no connection

A browser installs an app only from `https` or from this machine itself. So until the app is in the clouds, a phone cannot install it, and this part is done on the machine that serves it.

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 6.1 | Install the app: in Chrome, the button in the address bar; in Safari, File, Add to Dock | It opens in a window of its own, with its icon | 0032 |
| 6.2 | Turn Wi-Fi off and stop the server. Open the installed app | It opens. Saved briefings open | 0032 |
| 6.3 | Still with no connection, open a pack you downloaded | The briefing and the map are shown, and the map zooms | 0037 |

## 7. Plain sense

| # | Do | Must hold | Criterion |
| --- | --- | --- | --- |
| 7.1 | Give someone who has not seen it an out-of-date pack to open, and ask whether they should go | They say they must check again | 0037 |
| 7.2 | Ask them what is missing from it | They name the sources left out | 0021 |

## Record

One row for each time it is run. What failed goes under the table, with its issue.

| Date | Version (commit) | Run by | Browsers and screen reader | Passed | Failed | Not done |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-12-15, in part | `f1f4b19`, and `00c769b` as the fixes were made | The project owner; 5.1 by Claude Code | Safari 26.6.2 on macOS 26.6.2, with VoiceOver | 1.1 to 1.8, 2.1, 5.1 | 2.8 | 2.2 to 2.7, 3, 4, 5.2, 5.3, 6, 7 |

**It has not been run whole yet.** The run of 2026-12-15 was stopped, because the interface is to be redesigned and the results would not stand. All of it is run again after the redesign.

**2026-12-15, what was found:**

- **2.8 failed.** VoiceOver did not read the error for a file that is not a pack. The error now takes the focus (`00c769b`). It has not been tried with VoiceOver since, so it stays a fail. With it, the places where messages appear are no longer hidden while they are empty, on five screens.
- **1.3 passed, with a fault beside it.** How to choose where you go afterwards was not clear, and a place named in the request was hidden when it was not the start. Both are changed in `00c769b`, and tested.
- **5.1 was run on two PDFs:** the one in `web/tests/fixtures/pack.zip`, and one from a run with the model.
