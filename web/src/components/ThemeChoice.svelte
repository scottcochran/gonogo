<!--
  ThemeChoice: light, dark, or the system's setting (ADR 0038). Three radio
  buttons in a group, so the choice works by keyboard, touch and screen
  reader with nothing custom.
-->
<script lang="ts">
  import { choose, kept, THEMES, type Theme } from "../lib/theme";

  const names: Record<Theme, string> = { system: "System", light: "Light", dark: "Dark" };
  let current: Theme = $state(kept(localStorage));

  function pick(theme: Theme): void {
    current = theme;
    choose(theme, localStorage, document.documentElement);
  }
</script>

<fieldset class="themes">
  <legend>Theme</legend>
  {#each THEMES as theme (theme)}
    <label>
      <input type="radio" name="theme" value={theme} checked={current === theme} onchange={() => pick(theme)} />
      {names[theme]}
    </label>
  {/each}
</fieldset>

<style>
  .themes {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-3);
    margin: 0;
    padding: 0;
    border: 0;
  }

  legend {
    float: left;
    margin-right: var(--space-2);
    font-weight: 600;
  }

  label {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    min-height: var(--target-size);
    margin: 0;
    font-weight: 400;
    cursor: pointer;
  }

  input {
    width: 1.25rem;
    height: 1.25rem;
    margin: 0;
    accent-color: var(--color-accent);
  }
</style>
