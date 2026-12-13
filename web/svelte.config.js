// svelte.config.js: how Svelte compiles the components (ADR 0032). TypeScript
// in components is stripped by Vite's preprocessor. Every compiler warning,
// accessibility warnings included, fails svelte-check in scripts/check.sh.
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

export default {
  preprocess: vitePreprocess(),
};
