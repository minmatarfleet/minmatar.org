import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import CampaignActivePilotsExplainer from "@components/blocks/CampaignActivePilotsExplainer.astro";

async function render() {
  const container = await AstroContainer.create();
  return container.renderToString(CampaignActivePilotsExplainer);
}

test("A text link opens a dialog explaining the Sides pilot counts", async () => {
  const html = await render();

  expect(html).toMatch(/<button type="button"[^>]*class="[^"]*styless-button[^"]*highlight[^"]*"[^>]*>\s*How are these counted\?/);
  expect(html).toContain("How active pilots are counted");
});

test("Says what a pilot is, who counts and why a side is not the sum of its alliances", async () => {
  const html = await render();

  expect(html).toContain("in the last 30 days, as the killer or the victim");
  expect(html).toContain("whether or not they enlisted");
  expect(html).toContain("counts each pilot once, so it can be less than its alliances added up");
  expect(html).toContain("A dash means nobody from it was on a killmail");
});
