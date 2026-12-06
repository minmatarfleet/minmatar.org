// @vitest-environment node
/**
 * The onboarding pages pin their accept bar to the bottom of the screen. The
 * Alliance Deployment banner sits there too and publishes its top edge as
 * --bottom-bar-height, so a bar pinned at `bottom: 0` was hidden under it
 * (#3451 IND-8, and the SRP onboarding page's FLT-12).
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const PAGES = [
  "src/pages/industry/orders/onboarding.astro",
  "src/pages/ships/srp/onboarding.astro",
];

function bottom_bar_rule(source: string): string {
  const match = source.match(/\.bottom-bar\s*\{([^}]*)\}/);
  return match ? match[1] : "";
}

describe("onboarding accept bars", () => {
  for (const page of PAGES) {
    it(`${page} sits above the deployment banner`, () => {
      const rule = bottom_bar_rule(readFileSync(resolve(__dirname, "../..", page), "utf8"));
      expect(rule).toContain("position: fixed");
      expect(rule).toMatch(/bottom:\s*var\(--bottom-bar-height/);
    });
  }
});
