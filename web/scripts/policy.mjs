// policy.mjs: writes src/generated/policy.json, what the web app carries from
// the policy bundle. The fixed emergency guidance must show with no
// connection and when the service refuses (ADR 0031, 0032), so the app holds
// its own copy. The retention period is carried so the app can say how long
// the service keeps a briefing before the first request (ADR 0046). Policy stays the one source: scripts/check.sh runs this on
// the bundle it built and fails if the committed copy differs.
//
// Usage: node scripts/policy.mjs <built data.json> [output]
import { readFileSync, writeFileSync } from "node:fs";

const [source, output = new URL("../src/generated/policy.json", import.meta.url)] = process.argv.slice(2);
if (!source) {
  console.error("usage: node scripts/policy.mjs <built data.json> [output]");
  process.exit(2);
}

const { gonogo } = JSON.parse(readFileSync(source, "utf8"));
const carried = {
  emergency: gonogo.text.emergency,
  numbers: { unknown: gonogo.numbers.unknown, countries: gonogo.numbers.countries },
  request: { max_bytes: gonogo.limits.request.max_bytes },
  retention: { days: gonogo.limits.retention.days },
};
writeFileSync(output, JSON.stringify(carried, null, 2) + "\n");
