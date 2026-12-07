import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import CampaignEnlistBar from "@components/blocks/CampaignEnlistBar.astro";
import { campaign_detail, leaderboard_podium } from "../../../rust/fixtures/features/campaigns";

async function render(props: Record<string, unknown>) {
  const container = await AstroContainer.create();
  return container.renderToString(CampaignEnlistBar, {
    props: { leaderboard: leaderboard_podium, user_id: 1, ...props },
  });
}

test("Enlist on a scheduled campaign works without the hero's actions target (TRB-9)", async () => {
  const html = await render({ campaign: campaign_detail({ status: "scheduled" }) });
  const button = html.match(/<[^>]*hx-post="[^"]*action=enlist[^"]*"[^>]*>/)?.[0] ?? "";

  expect(button).toContain("source=bar");
  expect(button).toContain('hx-swap="none"');
  // The hero (and its #campaign-actions-… id) isn't rendered before the start.
  expect(button).not.toContain("hx-target");
});

test("The enlist result shows in the bar's status line", async () => {
  const html = await render({ campaign: campaign_detail({ is_enlisted: true }), flash: "You're enlisted." });

  expect(html).toContain("You&#39;re enlisted.");
});
