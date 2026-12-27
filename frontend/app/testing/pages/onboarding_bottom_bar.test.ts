// @vitest-environment node
/**
 * The onboarding pages used to pin their own accept bar to the bottom of the
 * screen, where the Deployment Update hid it (#3451 IND-8, FLT-12). Now the
 * button is a PageFormButton, which goes in the shared bottom bar.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

describe("onboarding accept buttons", () => {
  it("both onboarding pages use the shared bottom bar", () => {
    for (const page of ["industry/orders/onboarding", "ships/srp/onboarding"]) {
      const source = readFileSync(resolve(__dirname, "../../src/pages", `${page}.astro`), "utf8");
      expect(source).toContain("<PageFormButton");
      expect(source).not.toContain("position: fixed");
    }
  });
});
