// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";
import * as jose from "jose";

const get_links = vi.fn();
vi.mock("@helpers/api.minmatar.org/campaigns", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/campaigns")>()),
  get_campaign_discord_links: (...args: unknown[]) => get_links(...args),
}));

import Links from "@/pages/partials/campaign_discord_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "coordinator" }).encode();
const URL = "http://localhost:4321/partials/campaign_discord_component/?slug=auga";

const LINK = {
  id: 1,
  guild_id: "222",
  guild_name: "Allied",
  linked_by: "Rin",
  channels: [],
  last_posted_at: null,
  post_failed: false,
};

async function render() {
  const container = await AstroContainer.create();
  return container.renderToString(Links, {
    request: new Request(URL, { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
  });
}

test("says the alliance server gets the fleets, and who linked each server", async () => {
  get_links.mockResolvedValue([LINK]);

  const html = await render();

  expect(html).toContain("The alliance #schedule lists campaign fleets");
  expect(html).toContain("Linked by Rin");
  expect(html).toContain("Nothing posted yet");
  expect(html).not.toContain("arrive");
});

test("shows the last post and a failed one", async () => {
  get_links.mockResolvedValue([{ ...LINK, last_posted_at: "2026-12-19T18:00:00Z", post_failed: true }]);

  const html = await render();

  expect(html).toContain("Last post");
  expect(html).not.toContain("Nothing posted yet");
  expect(html).toContain("Check the bot can post there.");
});
