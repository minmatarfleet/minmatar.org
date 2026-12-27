/**
 * Refreshing the active timers also refreshes the page's two tools, by id: the
 * duplicates button over the list and Copy all timers at the foot.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
  can: () => false,
}));
vi.mock("@helpers/fetching/structures", () => ({
  fetch_structure_timers: vi.fn(async () => {
    const timer = new Date(Date.now() + 36e5).toISOString();
    const one = { timer, structure_type: "fortizar", corporation_name: "Sebiestor Tribe", system_name: "Amamake", name: "Home" };
    return [{ ...one, id: 1 }, { ...one, id: 2 }];
  }),
}));
vi.mock("@components/blocks/StructureTimerList.astro", async () => ({
  default: (await import("@components/compositions/Flexblock.astro")).default,
}));

import Partial from "../../../src/pages/partials/structure_timers_list_component.astro";

const get = async (query: string) => {
  const container = await AstroContainer.create();
  return container.renderToString(Partial, {
    request: new Request(`http://localhost/partials/structure_timers_list_component?${query}`),
  });
};
const tool = (html: string, name: string) =>
  html.match(new RegExp(`<div id="timers-${name}"[^>]*hx-swap-oob="true"[^>]*>[\\s\\S]*?</div>`))?.[0] ?? "";

test("hiding duplicates sends back a live Show duplicated button and the text to copy", async () => {
  const html = await get("active=true&duplicated=false");
  expect(tool(html, "duplicates")).toContain("duplicated=true");
  expect(html).toContain('id="timers-copy"');
  expect(html).toContain("[Amamake - Home]");
});

test("showing duplicates sends back Hide duplicated", async () => {
  const html = await get("active=true&duplicated=true");
  expect(tool(html, "duplicates")).toContain("duplicated=false");
});

test("the history list has neither tool", async () => {
  expect(await get("active=false&duplicated=false")).not.toContain("timers-duplicates");
});
