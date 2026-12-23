# web

The gonogo web app: a static progressive web app in Svelte 5 and TypeScript, built by Vite and served by the api from the same origin ([0032](../docs/adr/0032-web-app-served-by-the-api.md)). It is held to WCAG 2.2 AA in a light and a dark theme, from 320 CSS pixels wide ([0038](../docs/adr/0038-accessible-themed-responsive-interface.md)).

## Running it

Node is pinned in `.nvmrc` (24, the long-term release). Every package is pinned exactly in `package-lock.json`.

```sh
nvm use
npm ci
npm run build            # dist/, which the api serves (app/README.md)
npm run dev              # a development server, at http://localhost:5173/
```

The development server passes the api's paths (`/runs`, `/threads`, `/tiles`) to `python -m agents serve`, at `GONOGO_API` or `http://127.0.0.1:8000`. Start the api first (app/README.md). Without it, a run cannot be followed, and the app says so.

Once, for the interface checks: `npx playwright install chromium webkit`.

| Command | Does |
| --- | --- |
| `npm run check` | svelte-check: TypeScript in strict mode, and the Svelte compiler's warnings, accessibility ones included. Any warning fails |
| `npm test` | The unit tests (Vitest, in jsdom) |
| `npm run build` | Builds `dist/` |
| `npm run e2e` | The interface checks on the built app (Playwright with axe-core) |
| `npm run policy -- <data.json>` | Writes `src/generated/policy.json` from a built policy bundle |
| `node scripts/types.mjs ../app/schemas` | Writes `src/generated/plan.ts`, the plan's types, from its schema |
| `node scripts/checker.mjs ../app/schemas` | Writes `src/generated/checker.js`, which checks an opened pack's briefing against its schema |
| `node scripts/icons.mjs` | Draws the installed app's icons in `public/icons/` from `public/favicon.svg`. Run by hand when the mark changes |
| `scripts/map-assets.sh` | Fetches the map's fonts and sprites into `public/map/`, at a pinned commit, with their checksums. Run by hand, once |

The unit tests check the plans the Confirm screen builds against `app/schemas`. Run outside the tree, set `GONOGO_SCHEMAS` to that directory.

`scripts/check.sh` runs all of them on a copy outside the tree.

## Layout

| Path | Holds |
| --- | --- |
| `src/App.svelte` | The frame: the skip link, the header and theme choice, the screen the address names, and the emergency guidance at the foot of every page |
| `src/screens/` | One component per screen |
| `src/components/` | Parts screens share |
| `src/lib/tokens.css` | The design tokens: every colour, size and space, each colour written once for both themes |
| `src/lib/` | The api client, the session token, the theme, the routes, and what the app carries from policy |
| `src/generated/` | Files written by scripts, never by hand |
| `src/components/MapView.svelte` | The map: MapLibre, the basemap from the api or from an opened pack, the marks, routes and areas a screen gives it, and the crosshair for marking by keyboard |
| `src/components/PlaceFinder.svelte` | Looks a place up by its name and lists what matches, for the user to pick |
| `src/components/Briefing.svelte` | A briefing, rendered from the document alone: the verdict, the findings, the emergency plan, the routes, the sources and the map |
| `src/lib/briefing.ts` | Reading a briefing: the verdict's shape, whether it is out of date, and the plain words for the names policy uses |
| `src/lib/drawing.ts` | How the map draws each kind of area and route, which the map's key and the findings table share |
| `src/lib/clouds.ts` | The clouds this copy of the app can reach, and the cloud a run lives in |
| `src/lib/retention.ts` | The date the service deletes a run, from the time in its id and the period from policy |
| `src/lib/saved.ts` | Briefings saved on this device, in IndexedDB, at most 20 |
| `src/components/Keeping.svelte` | Under a briefing: when the service deletes it, deleting it now, and saving it on the device |
| `src/components/Download.svelte` | Under a briefing: making its download pack, its size, what it leaves out, and downloading it |
| `src/lib/pack.ts` | A pack's size in words, and handing the file to the browser to save |
| `src/screens/Saved.svelte` | The saved briefings, and one opened with no connection |
| `src/screens/Open.svelte` | A download pack opened from the device, with its own map and what it leaves out |
| `src/lib/opened.ts` | Opening a pack: finding its files, checking its briefing, and reading what was left out |
| `src/lib/zip.ts` | Reads a zip on the device, a file at a time, trusting nothing it says of itself |
| `src/testing/` | What the unit tests share: the briefing schema's examples, and small zips, whole and faulty |
| `public/theme.js` | Applies a kept theme before the first paint |
| `public/map/` | The map's fonts (Noto Sans, OFL) and sprites, from Protomaps' basemaps-assets; its README names the commit and licences |
| `public/icons/` | The installed app's icons |
| `headers.json` | The headers every response carries, the api's and the preview server's alike |
| `tests/` | The interface checks. `fixtures/pack.zip` is a pack the service's code made; `app/tests/test_pack.py` fails if that code would now make another, and says how to write it again |

## Rules

**Policy stays the one source of the fixed text.** The emergency sentences, the emergency numbers, the longest request and the retention period are generated from the built bundle into `src/generated/policy.json`. `scripts/check.sh` regenerates the file and fails if it differs ([0031](../docs/adr/0031-emergency-planning-policy.md)).

**Nothing inline, nothing from elsewhere.** The Content-Security-Policy in `headers.json` allows scripts, styles, fonts and connections from this origin only, and no inline script or style. The theme is applied by a file for that reason. When the app reaches the other clouds ([0033](../docs/adr/0033-public-entry-and-client-side-cloud-selection.md)), their origins join `connect-src`, and nothing else does.

**Components use tokens, never raw values.** A colour is written once in `tokens.css`, with `light-dark()`, and meets the contrast rules in both themes.

**Every screen is checked.** A new screen joins the list in `tests/interface.spec.ts`, which scans it with axe-core for WCAG 2.2 AA in Chromium and WebKit, in both themes, at 320, 768 and 1280 pixels, and checks that nothing scrolls sideways and the browser reports no error. A scan finds only part of the problems; [the manual checklist](../docs/accessibility-checklist.md) covers the rest.

**A message is there to be heard.** The place where messages appear has `role="status"` and stays in the page while it is empty, because a screen reader can miss one that is hidden until it has words. An error that comes as a browser's own window closes takes the focus instead.

**The map is never the only way.** Every mark, route and area is also written in text beside the map, and every place can be typed as coordinates. Severity is drawn by a line pattern and a label as well as a colour, and the key under the map names each pattern. Marking needs no drag: the user moves the map by keys, touch or mouse until the crosshair is over the place, and presses a button. The map itself is a separate chunk, loaded only when a run asks the user to mark the plan or a briefing is shown. It asks this origin for everything: tiles, fonts and sprites ([0036](../docs/adr/0036-maps-maplibre-and-pmtiles.md)).

**A place looked up by name is picked by the user** ([0054](../docs/adr/0054-a-place-looked-up-by-name.md)). When the service has a list of place names, each place in Confirm has a button that looks its name up. It looks only when pressed, never while the user types, and picks nothing itself. Each candidate gives its kind, county, nearest town and coordinates. One that is picked is marked and shown on the map, and can be moved like any other.

**A way by road is offered, and the user confirms it** ([0024](../docs/adr/0024-geocoding-and-routes-on-open-data.md)). When the service has a router, Confirm has a button that finds the way between the marked places. The way is drawn, and its length and time are written. A place more than 200 m from the way is said to be. The way counts only while the places, the points and the way of travelling are those it was found for: after a change the line is straight again, and the screen says so. The way back is asked for on its own, since one-way roads can part it from the way there. No way found, and a service that could not look, are different messages.

**A briefing is rendered from the document alone** ([0020](../docs/adr/0020-briefing-contract.md)). Its types are generated from `app/schemas/briefing`. The class of the verdict never changes what is shown: every briefing lists every finding, the whole ledger and the emergency plan. The verdict has a word, an icon and a colour, never colour alone. A briefing past its time is marked out of date before anything else. An emergency puts the fixed emergency text first, with no verdict. A briefing policy could not assess says so first, in words held in `src/lib/briefing.ts`, because the bundle may be what failed. The words for the policy's rule names are there too; a rule with no words yet is shown by its name.

**The client chooses the cloud** ([0033](../docs/adr/0033-public-entry-and-client-side-cloud-selection.md)). The clouds the app can reach are listed in `src/lib/clouds.ts`; on one machine there is one, `local`. A run starts in the current cloud, and when that cloud does not answer the next is offered. A run is followed in the cloud its id names, and when that cloud cannot be reached the app says so: a run cannot be moved.

**A run is followed, not polled.** The screen reads the run's events as they arrive (`src/lib/events.ts`; `EventSource` cannot send the token). When the stream ends the run is waiting or has ended, and the thread says which. A plan question opens Confirm; the answer resumes the run, and following picks up after the last event seen.

**The address names the screen.** Routes are written after `#`, so any path the api serves opens the app, and a saved copy needs no server. When the screen changes, focus moves to its heading and the page title names it.

**The user knows how long the service keeps a plan** ([0046](../docs/adr/0046-briefings-are-kept-seven-days.md)). Before the first request, Ask says the period, from policy. Under each briefing, Keeping gives the day the service deletes it, read from the run's id, and offers to delete it now. Deleting asks once more, and then forgets the run's token. A run the service no longer has is said to be gone, and the copy saved on the device is offered.

**A pack's size is said before it is downloaded** ([0037](../docs/adr/0037-downloads-and-offline-pack.md)). Download asks the service to make the pack, asks again each second until it is made, then gives its size on the button that fetches it. It names each source the pack leaves out. A refusal gives policy's reason and the time to try again. One button does both steps and is never disabled, so the keyboard stays where it was. A link cannot carry the run's token, so the app fetches the file and hands it to the browser.

**A saved briefing is the user's.** "Save on this device" keeps the briefing and how the run ended in IndexedDB, nothing else. At most 20 are kept; past that the user chooses one to delete, and nothing is dropped without asking. A saved copy is not updated: it says when it was saved, and marks itself out of date as any briefing does. Deleting it leaves the service's copy as it is.

**The app opens with no connection.** A service worker, generated by vite-plugin-pwa, precaches the built app with its map fonts and sprites, and answers a navigation with the app. It never answers the api's paths and caches nothing the api sends. It is built only for production, and the browser checks block it except in the tests that take the browser offline. A manifest lets a browser install the app, from `https` or from this machine itself.

**A pack opens with no service** ([0037](../docs/adr/0037-downloads-and-offline-pack.md)). "Open a pack" reads the zip in the browser. Nothing in it is sent, and nothing is kept: the file is already the user's copy. The map is read from the file a piece at a time, so a large one does not fill the memory, and the service's basemap is never asked for.

**A pack is not trusted.** It may be cut short, old or made by someone else. Each file's size is bounded and its checksum must match; only the map's is not worked out. The briefing must meet the whole schema, or none of it is shown, because the part left out could be the warning. The app cannot tell whether someone changed a pack with care after it was made, and the screen says so.

**What a pack leaves out is said before its verdict.** The list is read from the pack's read-me, in the form `app/src/agents/pack/build.py` writes. When the verdict cites a finding the pack does not hold, or the list cannot be read, the screen says results are missing even though it cannot name them.

**Tokens stay on the device.** The session token and each run's token are kept in local storage. The session token names no one and is used only to count ([0034](../docs/adr/0034-anonymous-sessions-quotas-and-abuse-controls.md)).
