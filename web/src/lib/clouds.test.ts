// clouds.test.ts: the client's choice of cloud (ADR 0033). A run is read
// in the cloud its id names; a start that got no answer is offered the next.
import { describe, expect, it } from "vitest";
import { CLOUDS, cloudOf, current, home, next, type Cloud } from "./clouds";

const RUN = "019c1a2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b";
const THREE: Cloud[] = [
  { alias: "aws", base: "https://aws.example" },
  { alias: "gcp", base: "https://gcp.example" },
  { alias: "azure", base: "https://azure.example" },
];

describe("clouds", () => {
  it("are one, local, on one machine", () => {
    expect(CLOUDS).toEqual([{ alias: "local", base: "" }]);
  });

  it("read a run's home from its id", () => {
    expect(home(`gcp-${RUN}`)).toBe("gcp");
    expect(home(`local-${RUN}`)).toBe("local");
    expect(home(`oracle-${RUN}`)).toBeUndefined();
  });

  it("find the cloud a run lives in, if the app knows it", () => {
    expect(cloudOf(`azure-${RUN}`, THREE)?.base).toBe("https://azure.example");
    expect(cloudOf(`aws-${RUN}`)).toBeUndefined();
    expect(cloudOf(`local-${RUN}`)?.base).toBe("");
  });

  it("start in the cloud that served the app", () => {
    expect(current(THREE, "https://gcp.example").alias).toBe("gcp");
    expect(current(THREE, "http://localhost:5173").alias).toBe("aws");
  });

  it("offer the next cloud, round to the first, and none when there is one", () => {
    expect(next(THREE[0]!, THREE)?.alias).toBe("gcp");
    expect(next(THREE[2]!, THREE)?.alias).toBe("aws");
    expect(next(CLOUDS[0]!)).toBeUndefined();
  });
});
