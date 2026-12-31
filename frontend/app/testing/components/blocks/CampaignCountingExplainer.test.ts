import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { afterAll, beforeAll, expect, test, vi } from "vitest";
import CampaignCountingExplainer from "@components/blocks/CampaignCountingExplainer.astro";

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date("2026-12-28T12:00:00Z")); });
afterAll(() => { vi.useRealTimers(); });

async function render(props: Record<string, unknown>) {
  const container = await AstroContainer.create();
  return container.renderToString(CampaignCountingExplainer, {
    props: { start_at: "2026-12-01T18:00:00Z", end_at: "2027-01-12T18:00:00Z", ...props },
  });
}

test("The dialog shows the campaign's own start and end in EVE time", async () => {
  const html = await render({});

  expect(html).toContain("How do we get these numbers?");
  // A plain white text link (StylessButton + the global highlight colour), not a Button.
  expect(html).toMatch(/<button type="button"[^>]*class="[^"]*styless-button[^"]*highlight[^"]*"[^>]*>\s*How do we get these numbers\?/);
  expect(html).toContain('datetime="2026-12-01T18:00:00Z"');
  expect(html).toContain("Tue 1 Dec, 18:00 EVE");
  expect(html).toContain("12 Jan 2027, 18:00 EVE");
  expect(html).toContain("during the campaign&#39;s dates");
});

test("A start late in the UTC day is not shifted by the server's time zone", async () => {
  const html = await render({ start_at: "2026-12-01T23:30:00Z" });

  expect(html).toContain("Tue 1 Dec, 23:30 EVE");
});

test("Third-party fights never count, and battles and kills both count", async () => {
  const html = await render({});

  expect(html).toContain("Fights between third parties may be shown");
  expect(html).toContain("Both battles and kills count in the campaign totals");
  expect(html).not.toContain("Added battle reports");
});

test("Problems go to the #help ticket channel the site links elsewhere", async () => {
  const html = await render({});

  expect(html).toContain("Found a problem?");
  expect(html).toMatch(/<a [^>]*href="https:\/\/discordapp\.com\/channels\/1041384161505722368\/1183401618943791186"[^>]*>#help<\/a>/);
});
