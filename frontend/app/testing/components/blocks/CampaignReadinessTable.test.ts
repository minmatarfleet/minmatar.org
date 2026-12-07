import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

vi.mock("@helpers/env", async (original) => ({
  ...(await original<typeof import("@helpers/env")>()),
  get_public_api_url: () => "https://api.example.test",
  get_app_url: (path = "") => `https://app.example.test${path}`,
}));

import CampaignReadinessTable from "@components/blocks/CampaignReadinessTable.astro";
import type { CampaignReadiness, CampaignReadinessCharacter } from "@dtypes/api.minmatar.org";

const row = (fields: Partial<CampaignReadinessCharacter>): CampaignReadinessCharacter => ({
  character_id: 2001,
  character_name: "Fariius",
  corporation_id: null,
  corporation_name: "",
  is_primary: false,
  token_type: "Basic",
  counts_for: "kills, losses, sites and advantage",
  state: "ready",
  included: true,
  action_url: "",
  refresh_labels: [],
  refresh_url: "",
  ...fields,
});

async function render(characters: CampaignReadinessCharacter[]) {
  const readiness: CampaignReadiness = {
    characters,
    tracked: characters.filter((character) => character.state === "ready").length,
    total: characters.length,
  };
  const container = await AstroContainer.create();
  return container.renderToString(CampaignReadinessTable, {
    props: { readiness, campaign_slug: "push-kamela" },
  });
}

test("a campaign-ready character the account page flags reads Needs refresh, not Good to go", async () => {
  const html = await render([
    row({
      refresh_labels: ["Faction Warfare"],
      refresh_url: "/api/eveonline/characters/add?character_id=2001&redirect_url=/account/campaigns/",
    }),
  ]);

  expect(html).toContain("Needs refresh");
  expect(html).toContain("Tracked");
  expect(html).not.toContain("Good to go");
  expect(html).toContain("character_id=2001");
});

test("an up-to-date campaign-ready character is still Good to go", async () => {
  const html = await render([row({})]);

  expect(html).toContain("Good to go");
  expect(html).not.toContain("Needs refresh");
});

test("an included character with missing scopes does not read Included", async () => {
  const html = await render([
    row({
      state: "needs_update",
      counts_for: "kills and losses",
      action_url: "/api/eveonline/characters/add?token_type=FactionWarfare&character_id=2001&redirect_url=/account/campaigns/",
    }),
  ]);

  expect(html).toContain("Missing scopes");
  expect(html).toContain("Kills only");
  expect(html).not.toMatch(/>\s*Included\s*</);
});

test("a lapsed token reads Re-add like the account page, and counts for nothing", async () => {
  const html = await render([
    row({
      state: "lapsed",
      counts_for: "nothing",
      action_url: "/api/eveonline/characters/add?token_type=FactionWarfare&character_id=2001&redirect_url=/account/campaigns/",
    }),
  ]);

  expect(html).toContain("Re-add");
  expect(html).toContain("Not counted");
  expect(html).not.toContain("Missing scopes");
});

// #3418: the corporation column was a bare logo with no name or tooltip.
test("the corporation column names the corporation beside its logo, with a tooltip", async () => {
  const html = await render([
    row({ corporation_id: 98000001, corporation_name: "Rattini Tribe" }),
  ]);

  expect(html).toMatch(/campaign-readiness-corporation__name[^>]*>Rattini Tribe</);
  expect(html).toContain('data-tippy-content="Rattini Tribe"');
});

test("a corporation the backend cannot name still shows its logo with alt text", async () => {
  const html = await render([row({ corporation_id: 98000002, corporation_name: "" })]);

  expect(html).toContain("98000002");
  expect(html).toContain('alt="Corporation"');
  expect(html).not.toContain("campaign-readiness-corporation__name");
});

// #3418: status tags were narrow and tiny next to the rest of the row.
test("status tags render at full size, not narrow", async () => {
  const html = await render([row({})]);

  expect(html).toMatch(/class="tag w-fit[^"]*"[^>]*>\s*Good to go/);
  expect(html).not.toMatch(/class="tag w-fit narrow/);
});

// #3418: "Update all" was green while each row's "Update" was red.
test("a row's Update button is green like Update all", async () => {
  const html = await render([
    row({
      state: "needs_update",
      action_url: "/api/eveonline/characters/add?token_type=FactionWarfare&character_id=2001&redirect_url=/account/campaigns/",
    }),
  ]);

  expect(html).toContain("Update all");
  expect(html).not.toContain("--button_background_color: var(--fleet-red)");
  expect(html.match(/--button_background_color: var\(--green\)/g)?.length ?? 0).toBeGreaterThanOrEqual(2);
});
