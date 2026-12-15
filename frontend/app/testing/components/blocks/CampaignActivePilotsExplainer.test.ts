import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import CampaignActivePilotsExplainer from "@components/blocks/CampaignActivePilotsExplainer.astro";

async function render() {
  const container = await AstroContainer.create();
  return container.renderToString(CampaignActivePilotsExplainer);
}

test("The Sides counts get the same How this is calculated link as the War block", async () => {
  const html = await render();

  expect(html).toMatch(/<button type="button"[^>]*class="[^"]*campaign-pilots-how[^"]*"[^>]*>[\s\S]*?How this is calculated/);
  expect(html).toContain('aria-haspopup="dialog"');
});

test("The dialog says who an active pilot is, why a side is not the sum of its alliances, and what the dash means", async () => {
  const html = await render();

  expect(html).toContain("Active pilots");
  expect(html).toContain("in the last 30 days, killer or victim");
  expect(html).toContain("it can be lower than its alliances added up");
  expect(html).toContain("A dash means no killmails in those 30 days");
  expect(html).toContain("Where kills count");
});
