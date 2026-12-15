<!--
  Swatch: a short sample of a line as the map draws it, so the key and the
  findings table show the same pattern (ADR 0036). Hidden from assistive
  technology: the word beside it carries the meaning.
-->
<script lang="ts">
  let {
    colour,
    dash,
    width = 3,
    fill = false,
  }: { colour: string; dash?: number[] | undefined; width?: number; fill?: boolean } = $props();

  // The map counts dashes in line widths; the swatch draws them the same.
  const pattern = $derived(dash?.map((each) => each * width).join(" "));
</script>

<svg class="swatch" viewBox="0 0 40 16" width="40" height="16" aria-hidden="true" focusable="false">
  {#if fill}
    <rect x="1" y="1" width="38" height="14" rx="2" style:fill={`var(${colour})`} opacity="0.18" />
  {/if}
  <line
    x1="2"
    y1="8"
    x2="38"
    y2="8"
    style:stroke={`var(${colour})`}
    stroke-width={width}
    stroke-dasharray={pattern}
    stroke-linecap="butt"
  />
</svg>

<style>
  .swatch {
    flex: none;
    vertical-align: middle;
  }

  @media (forced-colors: active) {
    .swatch line {
      stroke: CanvasText;
    }
  }
</style>
