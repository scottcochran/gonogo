# Diagrams

Generated SVG diagrams of the design, drawn from the ADRs in [docs/adr/](../docs/adr/README.md). Each diagram is a small Python module; nothing is drawn by hand. The method is the TOPAK diagram family's (`../TOPAK/diagrams`), and [`src/lib.py`](src/lib.py) is a trimmed port of its library.

| Id | Diagram | Draws |
| --- | --- | --- |
| A1 | [Architecture](A1-architecture-2026.12.09.svg) | The three clouds, each with Kafka, the agents, Postgres, MM2 and its external listener, and the six MM2 flows through the internet. ADR 0003 to 0007, 0009 to 0011 |
| A2 | [MirrorMaker 2 mesh](A2-mm2-mesh-2026.12.09.svg) | One flow, gcp to aws, from the inside; ADR 0006's placement and settings tables in full; the filter; the group-id rule; the alternatives rejected and the open questions. ADR 0005 to 0007 |

[![A1](A1-architecture-2026.12.09.svg)](A1-architecture-2026.12.09.svg)

## Light and dark

Every colour is written twice: as a presentation attribute, which is the light theme and what renderers without CSS show, and as a class whose CSS custom property switches under `prefers-color-scheme: dark`. Browsers, GitHub and the VS Code preview therefore follow the viewer's theme. A diagram shown as an image follows the browser's or the operating system's colour scheme, which is usually the same as the site's theme. To force a theme, set `data-theme="dark"` or `data-theme="light"` on the root `<svg>`.

The light page behind the cards is TOPAK's measured grey (`#eaeaea`), so white cards stand off it; in dark, page and cards are near-black.

## Visual language

| Accent | Meaning |
| --- | --- |
| blue | Kafka, the data plane; also the Accepted status pill |
| teal | the agents (api, worker) |
| green | agent state (Postgres); a filter match |
| violet | MirrorMaker 2 and its flows |
| red | the internet boundary, listeners and allowlists, hazards, open questions |
| grey | cloud services outside the cluster; rejected alternatives |
| brown | clients |
| amber, dashed | Proposed |

**Status is shown, not implied.** Each card names the ADR it is drawn from and that ADR's status pill (Accepted, Proposed, Open question). Nothing is deployed, and each diagram's status strip says so. Topic names that no ADR fixes are labelled illustrative.

## Generating

```zsh
uv run --no-project --python 3.9 python diagrams/gen-diagrams.py        # all
uv run --no-project --python 3.9 python diagrams/gen-diagrams.py A2     # one
```

Each run prints the SVG path and any `WARNING` lines (text overlapping text, text off the canvas, cards or tables that partly overlap). A diagram is done when it prints no warnings **and** both themes have been looked at, because the check cannot see an arrow through a card or poor contrast. To render both themes as PNGs, TOPAK's render script works on these files (light through `rsvg-convert`, dark through headless Chrome):

```zsh
uv run ../TOPAK/skills/generating-corpus-diagrams/skills/generating-corpus-diagrams/scripts/render.py \
  diagrams/A1-architecture-2026.12.09.svg --out "$TMPDIR/render/A1"
```

**The interpreter is pinned.** The output is byte-for-byte deterministic, but Python 3.12 changed float `sum()`, so another interpreter moves coordinates. Generate under 3.9 as above; a regeneration that changes a diagram whose ADRs have not changed is a finding, not noise.

## Changing a diagram

- A diagram says what the ADRs say. When an ADR changes, change the module, regenerate, look at both themes, and update the date in `DATE` (`src/lib.py`) and in the links if the change is a new cut.
- A new diagram is a new module `src/d_<id>_<slug>.py` exposing `ID`, `SLUG` and `build()`, and a row in the table above.
- `src/metrics.py` holds Liberation Sans advance widths (copied from TOPAK) so text is measured without fonts installed.
