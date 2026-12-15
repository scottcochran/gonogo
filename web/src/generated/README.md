# Generated files

Written by scripts, never by hand. `scripts/check.sh` fails if one differs from what its script writes.

| File | Written by | From |
| --- | --- | --- |
| `policy.json` | `scripts/policy.mjs` | The built policy bundle: the fixed emergency sentences, the emergency numbers and the longest request |
| `plan.ts` | `scripts/types.mjs` | `app/schemas/plan`: the types of the plan the Confirm screen sends. Rules the generator cannot type are checked by the unit tests against the schema itself |
