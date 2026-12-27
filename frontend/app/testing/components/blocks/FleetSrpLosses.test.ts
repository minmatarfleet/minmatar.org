// The viewer's losses on a finished fleet (#3788).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, it } from "vitest";

import FleetSrpAction from "@components/blocks/FleetSrpAction.astro";
import FleetSrpLosses from "@components/blocks/FleetSrpLosses.astro";
import type { SrpLoss } from "@helpers/srp_claim";
import { every_answer, guardian_loss, three_losses } from "../../../rust/fixtures/features/srp_claims";

const render = async (component: typeof FleetSrpLosses, losses: SrpLoss[]) =>
  (await AstroContainer.create()).renderToString(component, { props: { losses, fleet_id: 3788 } });

it("opens one loss's form directly, and a list to pick from for several", async () => {
  expect(await render(FleetSrpLosses, [guardian_loss])).toContain("You lost a Guardian");
  expect(await render(FleetSrpAction, [guardian_loss])).toContain("killmail_id=131000001");
  expect(await render(FleetSrpLosses, three_losses)).toContain("You lost 3 ships");
  expect(await render(FleetSrpAction, three_losses)).not.toContain("killmail_id=");
});

it("counts down to the first loss that expires", async () => {
  const soon = new Date(Date.now() + 5 * 3_600_000 - 1000).toISOString();
  expect(await render(FleetSrpLosses, [guardian_loss, { ...three_losses[1], expires_at: soon }])).toContain("Expires in 5 hours.");
});

it("lists what became of each once one is decided, those to submit first", async () => {
  const html = await render(FleetSrpLosses, every_answer);
  expect(html.indexOf("Damnation")).toBeLessThan(html.indexOf("The SRP team has it."));
  expect(html.match(/killmail_id=/g)).toHaveLength(1);
});

it("is there but hidden without losses, so a claim made by link still shows up", async () => {
  const html = await render(FleetSrpLosses, []);
  expect(html).toMatch(/id="srp-losses"[^>]*hidden/);
  expect(html).toContain("srp-claimed from:body");
});

it("puts Submit killmail in the page's button only while every loss is open", async () => {
  expect(await render(FleetSrpAction, three_losses)).toContain("Submit killmail");
  for (const losses of [[], every_answer])
    expect(await render(FleetSrpAction, losses)).not.toContain("Submit killmail");
});
