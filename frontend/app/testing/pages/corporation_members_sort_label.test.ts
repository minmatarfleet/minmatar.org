// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";
import * as jose from "jose";

vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_members: async () => [],
}));

import MembersTable from "@/pages/partials/corporation_members_table_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/corporation_members_table_component/?corporation_id=98000001&focus=mining";

async function render(query: string) {
  const container = await AstroContainer.create();
  return container.renderToString(MembersTable, {
    request: new Request(`${URL}${query}`, { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
  });
}

test("sorting by Mining fleets says so, not most fleets", async () => {
  const html = await render("&sort=mining_fleets");

  expect(html).toContain("sorted by most mining fleets");
  expect(html).not.toContain("sorted by most fleets");
});

test("the reversed Mining fleets sort names it too", async () => {
  const html = await render("&sort=mining_fleets&dir=asc");

  expect(html).toContain("most mining fleets, reversed");
});
