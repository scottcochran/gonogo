<!--
  Briefing: one briefing, rendered from the document alone (ADR 0020, 0030,
  0031, 0032). The class of the verdict never changes what is shown: every
  outcome lists every finding, the whole ledger and, where there is one, the
  emergency plan. A briefing past its time is marked out of date before
  anything else.

  What comes first depends on how the run ended. An emergency puts the fixed
  emergency text first and has no verdict. A briefing policy could not assess
  says so first, in the app's own words, because the bundle may be what
  failed. On a narrow screen the map follows the text; on a wide one it sits
  beside it (ADR 0038).
-->
<script lang="ts">
  import { sentence, unknownPlaceNumbers } from "../lib/policy";
  import type { Ended } from "../lib/api";
  import {
    blocker,
    byDomain,
    condition,
    distance,
    NO_SECOND_WAY_WORDS,
    DOMAIN_WORDS,
    duration,
    FACILITY_LIMITS,
    FACILITY_WORDS,
    FAILURE,
    leftOut,
    listName,
    meets,
    MODE_WORDS,
    noneListed,
    outOfDate,
    PROFILE_WORDS,
    routeName,
    shortfall,
    shown,
    sourceName,
    status,
    when,
    type Briefing,
    type Finding,
  } from "../lib/briefing";
  import { COLOURS, EDGES } from "../lib/drawing";
  import { WHERE } from "../lib/clouds";
  import { written } from "../lib/plan";
  import type { Position } from "../generated/plan";
  import Swatch from "./Swatch.svelte";
  import Verdict from "./Verdict.svelte";

  let {
    briefing,
    ended,
    now = new Date(),
    from = "service",
  }: {
    briefing: Briefing;
    ended?: Ended | undefined;
    now?: Date;
    // Where the map's basemap is: the service, or the pack this came from.
    from?: Blob | "service" | "none";
  } = $props();

  // The map is large, so it loads after the text.
  const mapping = () => import("./BriefingMap.svelte");

  const zone = $derived(briefing.plan?.window?.time_zone);
  const at = (utc: string) => when(utc, zone);
  const verdict = $derived(shown(briefing));
  const stale = $derived(outOfDate(briefing, now));
  const findings = $derived(new Map(briefing.findings.map((each) => [each.id, each])));
  const headline = (id: string) => findings.get(id)?.headline;
  // A pack leaves out what may not be passed on, and its verdict still counts
  // it (ADR 0037). Anywhere else, every finding cited is here.
  const cited = (id: string) => headline(id) ?? "A finding that is not in this copy of the briefing";
  const plan = $derived(briefing.emergency_plan);
  const allRoutes = $derived([...(briefing.routes?.ingress ?? []), ...(briefing.routes?.egress ?? [])]);

  function routeWords(id: string): string {
    for (const leg of ["ingress", "egress"] as const) {
      const routes = briefing.routes?.[leg] ?? [];
      const found = routes.find((each) => each.id === id);
      if (found !== undefined) return routeName(leg, found, routes).toLowerCase();
    }
    return id;
  }

  function trigger(finding: string): string | undefined {
    const route = plan?.triggers.find((each) => each.finding === finding)?.route;
    return route === undefined ? undefined : routeWords(route);
  }

  // Numbers: the briefing's own, or those the run sent when it ended, or the
  // app's for a place that is not known.
  const numbers = $derived(
    plan?.numbers.length ? plan.numbers : ended?.guidance?.numbers?.length ? ended.guidance.numbers : unknownPlaceNumbers,
  );

  const REASONS: Record<string, string> = {
    "phrase-matched": "Your request used words that signal an emergency happening now.",
    "label-confirmed": "A check of your request found that it describes an emergency happening now.",
  };

  function level(finding: Finding): string {
    return `${finding.urgency}, ${finding.certainty.toLowerCase()}`;
  }

  function period(finding: Finding): string {
    const parts: string[] = [];
    if (finding.effective !== undefined) parts.push(`from ${at(finding.effective)}`);
    if (finding.expires !== undefined) parts.push(`until ${at(finding.expires)}`);
    else parts.push("with no end given");
    return parts.join(" ");
  }
</script>

<article class="briefing">
  <div class="text">
    {#if stale && briefing.valid_until !== undefined}
      <p class="stale" role="note">
        <strong>Out of date.</strong> This briefing stopped being reliable at {at(briefing.valid_until)}. Get a new one
        before you go.
      </p>
    {/if}

    {#if briefing.outcome.kind === "emergency"}
      <section class="act" aria-labelledby="act-heading">
        <h2 id="act-heading">If anyone is in danger now</h2>
        <p class="first">{sentence("act-now")}</p>
        <!-- The fixed sentence is above; the service's guidance may open with it too. -->
        {#each (ended?.guidance?.instructions ?? []).filter((each) => each.key !== "act-now") as instruction (instruction.key)}
          <p>{instruction.text}</p>
        {/each}
        <ul class="numbers">
          {#each numbers as entry (entry.number)}
            <li>{entry.service}: <a href={`tel:${entry.number}`}>{entry.number}</a></li>
          {/each}
        </ul>
      </section>
      <section aria-labelledby="why-heading">
        <h2 id="why-heading">Why you see this</h2>
        <p>{REASONS[briefing.outcome.reason ?? ""] ?? "Your request looked like an emergency happening now."}</p>
        <p>
          So there is no verdict on a plan. If this is not an emergency, <a href="#/">start a new briefing</a> and describe
          the plan.
        </p>
        {#if briefing.place !== undefined}
          <p>
            The place as understood: {briefing.place.name ?? "not named"}{#if briefing.place.geometry?.type === "Point"},
              at {written(briefing.place.geometry.coordinates as Position)}{/if}.
          </p>
        {/if}
      </section>
    {:else if verdict.kind === "failure"}
      <p class="notice failed" role="note">{FAILURE.notice}</p>
      <Verdict
        verdict="do-not-proceed"
        sentence={FAILURE.sentence}
        failed
        generated={briefing.generated}
        {zone}
      />
    {:else if verdict.kind === "verdict"}
      <Verdict
        verdict={verdict.verdict.class}
        sentence={verdict.verdict.sentence}
        generated={briefing.generated}
        validUntil={briefing.valid_until}
        {zone}
      />
    {/if}

    {#if briefing.notices !== undefined}
      <ul class="notices">
        {#each briefing.notices as notice (notice.key)}
          <li>{notice.text}</li>
        {/each}
      </ul>
    {/if}

    {#if briefing.summary !== undefined}
      <section aria-labelledby="summary-heading">
        <h2 id="summary-heading">Summary</h2>
        <p class="summary">{briefing.summary.text}</p>
      </section>
    {/if}

    {#if verdict.kind === "verdict"}
      {@const reached = verdict.verdict}
      <section aria-labelledby="rests-heading">
        <h2 id="rests-heading">What the verdict rests on</h2>
        <h3>What blocks the plan</h3>
        {#if reached.blockers.length === 0}
          <p>Nothing that blocks the plan was reported.</p>
        {:else}
          <ul>
            {#each reached.blockers as entry, index (index)}
              <li>
                {blocker(entry.rule)}
                {#if entry.finding !== undefined}
                  <br /><span class="cited">{cited(entry.finding)}</span>
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
        <h3>What is missing</h3>
        {#if reached.shortfalls.length === 0}
          <p>Nothing that was needed is missing.</p>
        {:else}
          <ul>
            {#each reached.shortfalls as entry, index (index)}
              <li>
                {shortfall(entry, headline)}
                {#if entry.sources !== undefined}
                  Short of: {entry.sources.map((id) => sourceName(briefing, id)).join(", ")}.
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
        <h3>What to watch for</h3>
        {#if reached.conditions.length === 0}
          <p>There are no conditions.</p>
        {:else}
          <ul>
            {#each reached.conditions as entry (entry.finding)}
              <li>
                <span class="cited">{cited(entry.finding)}</span><br />
                {condition(entry.rule)}
                {#if trigger(entry.finding) !== undefined}
                  <strong>If it comes about, leave by the {trigger(entry.finding)}.</strong>
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
      </section>
    {/if}

    <section aria-labelledby="findings-heading">
      <h2 id="findings-heading">
        {briefing.outcome.kind === "emergency" ? "What the sources report for the place" : "What the sources reported"}
      </h2>
      {#if briefing.findings.length === 0}
        <p>
          No source reported anything for this {briefing.outcome.kind === "emergency" ? "place" : "plan"}. That does not
          mean nothing is there: see which sources answered, below.
        </p>
      {/if}
      {#each byDomain(briefing.findings) as group (group.domain)}
        <table class="findings">
          <caption>{DOMAIN_WORDS[group.domain]}</caption>
          <thead>
            <tr>
              <th scope="col">Finding</th>
              <th scope="col">Severity</th>
              <th scope="col">Where</th>
            </tr>
          </thead>
          <tbody>
            {#each group.findings as finding (finding.id)}
              <tr>
                <td>
                  <a href={finding.link}>{finding.headline}</a>
                  <span class="detail">{sourceName(briefing, finding.source.id)}, {period(finding)}.</span>
                  {#if finding.method === "extracted" && finding.quote !== undefined}
                    <span class="detail">Read from its words: “{finding.quote}”</span>
                  {/if}
                </td>
                <td>
                  <span class="severity"
                    ><Swatch
                      colour={COLOURS[finding.severity]}
                      dash={EDGES[finding.severity].dash}
                      width={EDGES[finding.severity].width}
                    />{finding.severity}</span
                  >
                  <span class="detail">{level(finding)}</span>
                </td>
                <td>
                  {finding.area.name ?? "An area with no name"}
                  <span class="detail">
                    {finding.relation === "on-plan" ? "On" : "Near"}
                    {meets(finding.meets)}.
                  </span>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/each}
    </section>

    {#if plan !== undefined}
      <section aria-labelledby="plan-heading">
        <h2 id="plan-heading">If it goes wrong</h2>
        <h3>Emergency numbers</h3>
        <ul class="numbers">
          {#each numbers as entry (entry.number)}
            <li>{entry.service}: <a href={`tel:${entry.number}`}>{entry.number}</a></li>
          {/each}
        </ul>
        {#each plan.instructions as instruction (instruction.key)}
          <p>{instruction.text}</p>
        {/each}
        {#if !plan.instructions.some((each) => each.key === "coverage-unknown" || each.key === "coverage-gaps")}
          <p>{sentence(plan.communications.gaps.length ? "coverage-gaps" : "coverage-unknown")}</p>
        {/if}
        {#if plan.communications.gaps.length}
          <ul>
            {#each plan.communications.gaps as gap, index (index)}
              <li>{sourceName(briefing, gap.source)} reports no coverage in an area on the map, as of {at(gap.fetched)}.</li>
            {/each}
          </ul>
        {/if}
        <h3>Nearest help</h3>
        {#if plan.facilities.length > 0}
          <ul>
            {#each plan.facilities as facility, index (index)}
              <li>
                <strong>{FACILITY_WORDS[facility.kind]}:</strong>
                {facility.name}, {distance(facility.distance_m)} away, at {written(facility.location.coordinates)}.
                <span class="detail">From {listName(plan, facility.source)}, as of {at(facility.fetched)}.</span>
              </li>
            {/each}
          </ul>
          <p>{FACILITY_LIMITS}</p>
        {/if}
        {#each noneListed(plan) as none (none)}
          <p>{none}</p>
        {/each}
        <h3>Times to check in</h3>
        {#if plan.check_ins.length === 0}
          <p>No times were set.</p>
        {:else}
          <ul>
            {#each plan.check_ins as time (time)}
              <li>{at(time)}</li>
            {/each}
          </ul>
        {/if}
      </section>
    {/if}

    {#if allRoutes.length > 0 && briefing.routes !== undefined}
      <section aria-labelledby="routes-heading">
        <h2 id="routes-heading">Ways in and out</h2>
        {#each [["ingress", briefing.routes.ingress], ["egress", briefing.routes.egress]] as const as [leg, routes] (leg)}
          <ul class="routes">
            {#each routes as route (route.id)}
              <li>
                <strong>{routeName(leg, route, routes)}:</strong>
                {distance(route.distance_m)}{#if route.duration_minutes !== undefined}, about {duration(
                    route.duration_minutes,
                  )} without traffic{/if}.
                {#if "lost" in route && route.lost === true}
                  <strong class="lost">Lost: a closure lies on it with no way round.</strong>
                {:else if "avoids" in route && route.avoids !== undefined}
                  It goes round a closure, and is not the way in your plan: {route.avoids.map(cited).join("; ")}.
                {:else if "lost" in route}
                  No source reported a closure on it.
                {/if}
                {#if "independent" in route && route.independent !== undefined}
                  {route.independent
                    ? "It uses other roads than the main way out, except near each end."
                    : "It shares the stretch of the main way out most likely to close."}
                {/if}
              </li>
            {/each}
          </ul>
        {/each}
        {#if briefing.routes.no_second_way !== undefined}
          <p>{NO_SECOND_WAY_WORDS[briefing.routes.no_second_way]}</p>
        {/if}
        {#if briefing.routes.data_date !== undefined}
          <p class="detail">Routes from map data of {briefing.routes.data_date}.</p>
        {/if}
      </section>
    {/if}

    <section aria-labelledby="sources-heading">
      <h2 id="sources-heading">Sources checked</h2>
      <table class="sources">
        <thead>
          <tr>
            <th scope="col">Source</th>
            <th scope="col">Answer</th>
          </tr>
        </thead>
        <tbody>
          {#each briefing.sources as line (line.id)}
            <tr>
              <td>
                <a href={line.link}>{line.name}</a>
                <span class="detail">{line.domains.map((each) => DOMAIN_WORDS[each]).join(", ")}</span>
              </td>
              <td>
                {status(line)}
                {#if line.facts?.fetched !== undefined}
                  <span class="detail">As of {at(line.facts.fetched)}.</span>
                {/if}
                {#if line.facts?.outside}
                  <span class="detail">
                    {line.facts.outside}
                    {line.facts.outside === 1 ? "finding" : "findings"} outside the area assessed, not listed.
                  </span>
                {/if}
                {#if line.facts?.left_out}
                  <span class="detail">{leftOut(line.facts.left_out)}</span>
                {/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </section>

    {#if briefing.plan !== undefined}
      {@const asked = briefing.plan}
      <section aria-labelledby="assessed-heading">
        <h2 id="assessed-heading">What was assessed</h2>
        <dl>
          {#if asked.profile !== undefined}
            <dt>Kind of plan</dt>
            <dd>{PROFILE_WORDS[asked.profile] ?? asked.profile}</dd>
          {/if}
          {#each asked.destination ?? [] as place, index (index)}
            <dt>Destination</dt>
            <dd>{place.name ?? "Not named"}</dd>
          {/each}
          {#if asked.ingress?.place !== undefined}
            <dt>The way there</dt>
            <dd>From {asked.ingress.place.name ?? "the start"}{asked.ingress.mode ? `, ${MODE_WORDS[asked.ingress.mode]}` : ""}</dd>
          {/if}
          {#if asked.egress?.place !== undefined}
            <dt>The way back</dt>
            <dd>To {asked.egress.place.name ?? "the end"}{asked.egress.mode ? `, ${MODE_WORDS[asked.egress.mode]}` : ""}</dd>
          {/if}
          {#if asked.window?.arrive !== undefined}
            <dt>Arrive</dt>
            <dd>{at(asked.window.arrive)}</dd>
          {/if}
          {#if asked.window?.depart !== undefined}
            <dt>Leave</dt>
            <dd>{at(asked.window.depart)}</dd>
          {/if}
        </dl>
        {#if briefing.envelope !== undefined}
          {@const margins = briefing.envelope.margins}
          <p>
            The sources were asked about {margins.destination_radius_km} km around the destination and {margins.ingress
              .corridor_width_km} km either side of each route, from {at(briefing.envelope.window.start)} to {at(
              briefing.envelope.window.end,
            )}. That is the area drawn on the map with a dashed edge.
          </p>
        {/if}
      </section>
    {/if}

    <details class="provenance">
      <summary>How this briefing was made</summary>
      <dl>
        <dt>Where</dt>
        <dd>The service {WHERE[briefing.provenance.cloud]}, version {briefing.provenance.app.version}</dd>
        <dt>Policy</dt>
        <dd>
          Contract {briefing.provenance.policy.contract},
          <span class="digest">{briefing.provenance.policy.digest}</span>
        </dd>
        {#if verdict.kind === "verdict"}
          <dt>Rules behind the verdict</dt>
          <dd>{verdict.verdict.rules.join(", ")}</dd>
        {/if}
        <dt>Models</dt>
        <dd>
          {briefing.provenance.models.length === 0
            ? "None"
            : briefing.provenance.models.map((each) => `${each.role}: ${each.id}`).join(", ")}
        </dd>
        <dt>Policy decisions</dt>
        <dd>{briefing.provenance.decisions.length}</dd>
      </dl>
    </details>
  </div>

  <section class="side" aria-labelledby="map-heading">
    <h2 id="map-heading">Map</h2>
    {#await mapping()}
      <p>Loading the map.</p>
    {:then { default: BriefingMap }}
      <BriefingMap {briefing} {from} />
    {:catch}
      <p>The map could not be loaded. Everything it shows is listed on this page.</p>
    {/await}
  </section>
</article>

<style>
  .briefing {
    display: grid;
    gap: var(--space-5);
  }

  .text {
    min-width: 0;
  }

  .text > :global(* + *) {
    margin-top: var(--space-4);
  }

  .side {
    min-width: 0;
  }

  @media (min-width: 60rem) {
    .briefing {
      grid-template-columns: minmax(0, 1fr) minmax(0, 28rem);
      align-items: start;
    }

    .side {
      position: sticky;
      top: var(--space-4);
    }
  }

  h2 {
    margin-bottom: var(--space-2);
  }

  h3 {
    margin: var(--space-3) 0 var(--space-1);
    font-size: var(--font-size-body);
  }

  .stale,
  .notice {
    padding: var(--space-3) var(--space-4);
    border: 2px solid var(--color-danger);
    border-radius: var(--radius);
    background: var(--color-danger-surface);
    font-size: var(--font-size-large);
  }

  .act {
    padding: var(--space-3) var(--space-4);
    border: 2px solid var(--color-danger);
    border-radius: var(--radius);
    background: var(--color-danger-surface);
  }

  .act h2 {
    margin-top: 0;
    color: var(--color-danger);
  }

  .first {
    font-size: var(--font-size-large);
    font-weight: 700;
  }

  .numbers a {
    font-weight: 700;
  }

  .notices {
    padding-left: var(--space-5);
    color: var(--color-text-muted);
  }

  .summary {
    max-width: var(--measure);
  }

  .cited {
    font-weight: 600;
  }

  .lost {
    color: var(--color-danger);
  }

  table {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: var(--space-4);
  }

  caption {
    text-align: left;
    font-weight: 700;
    padding: var(--space-2) 0;
  }

  th,
  td {
    padding: var(--space-2);
    border-bottom: var(--border-width) solid var(--color-border);
    text-align: left;
    vertical-align: top;
    overflow-wrap: anywhere;
  }

  th {
    font-size: var(--font-size-small);
  }

  .findings th:nth-child(2) {
    width: 7.5rem;
  }

  .detail {
    display: block;
    color: var(--color-text-muted);
    font-size: var(--font-size-small);
  }

  .severity {
    display: inline-flex;
    gap: var(--space-1);
    align-items: center;
    font-weight: 600;
  }

  .severity :global(svg) {
    width: 1.5rem;
  }

  dl {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: var(--space-1) var(--space-4);
  }

  dt {
    font-weight: 600;
  }

  dd {
    margin: 0;
  }

  .digest {
    overflow-wrap: anywhere;
    font-family: ui-monospace, monospace;
    font-size: var(--font-size-small);
  }

  .provenance summary {
    cursor: pointer;
    padding: var(--space-2) 0;
    font-weight: 600;
  }

  @media (max-width: 30rem) {
    dl {
      grid-template-columns: minmax(0, 1fr);
    }

    dd {
      margin-bottom: var(--space-2);
    }
  }
</style>
