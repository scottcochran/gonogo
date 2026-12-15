# Generated files

Written by scripts, never by hand. `scripts/check.sh` fails if one differs from what its script writes.

| File | Written by | From |
| --- | --- | --- |
| `policy.json` | `scripts/policy.mjs` | The built policy bundle: the fixed emergency sentences, the emergency numbers, the longest request and the retention period |
| `plan.ts` | `scripts/types.mjs` | `app/schemas/plan`: the types of the plan the Confirm screen sends. Rules the generator cannot type are checked by the unit tests against the schema itself |
| `briefing.ts` | `scripts/types.mjs` | `app/schemas/briefing`, with the finding, plan and common schemas it names: the types of the briefing the app renders. Both shapes of the verdict are kept |
