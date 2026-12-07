// Schedule fleet says why it can't open when the account has no main
// character, and links to the account page to set one (#3490). Other
// failures keep the error that asks to reload or open a ticket.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: "features", led_corporations: [] }),
  can: () => true,
}));
vi.mock("@helpers/api.minmatar.org/tribes", () => ({
  get_publishable_groups: vi.fn(async () => []),
}));
vi.mock("@helpers/api.minmatar.org/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fleets")>()),
  get_campaign_hosts: vi.fn(async () => []),
  get_audiences: vi.fn(async () => []),
  get_locations: vi.fn(async () => []),
}));
vi.mock("@helpers/fetching/characters", () => ({ get_user_character: vi.fn() }));
vi.mock("@helpers/fetching/doctrines", () => ({ fetch_doctrine_options: vi.fn(async () => []) }));
vi.mock("@helpers/fetching/campaigns", () => ({ fetch_campaign_options: vi.fn(async () => []) }));
vi.mock("@helpers/fetching/voice_options", async (original) => ({
  ...(await original<typeof import("@helpers/fetching/voice_options")>()),
  fetch_voice_options: vi.fn(async () => []),
}));
vi.mock("@helpers/notifications", () => ({ send_active_fleet_notification: vi.fn() }));

import Page from "../../src/pages/fleets/add.astro";
import { get_user_character } from "@helpers/fetching/characters";
import { get_locations } from "@helpers/api.minmatar.org/fleets";

const NO_MAIN = "Your account has no main character.";
const RELOAD = "Try reloading the page";

const main_character = {
  character_id: 2001,
  character_name: "BearThatCares",
  corporation_id: 0,
  corporation_name: "",
  user_id: 1,
  scopes: [],
};

const open_page = async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Page, {
    request: new Request("http://localhost/fleets/add/"),
  });
  return { status: response.status, html: await response.text() };
};

beforeEach(() => {
  vi.mocked(get_user_character).mockReset();
  vi.mocked(get_locations).mockReset();
  vi.mocked(get_locations).mockResolvedValue([]);
});

test("an account with no main character is told so and sent to its account page", async () => {
  vi.mocked(get_user_character).mockResolvedValue(null as never);
  const { status, html } = await open_page();

  expect(status).toBe(200);
  expect(html).toContain(NO_MAIN);
  expect(html).toMatch(/href="\/account\/"/);
  expect(html).not.toContain(RELOAD);
  expect(html).not.toContain('id="objective"');
  expect(html).not.toContain("Fill in the fleet");
});

test("a failed fetch keeps the reload or ticket error, without the account link", async () => {
  vi.mocked(get_user_character).mockResolvedValue(main_character as never);
  vi.mocked(get_locations).mockRejectedValue(new Error("Error fetching locations", { cause: 500 }));
  const { status, html } = await open_page();

  expect(status).toBe(200);
  expect(html).toContain("Error fetching locations");
  expect(html).toContain(RELOAD);
  expect(html).not.toContain(NO_MAIN);
});

test("a pilot with a main gets the form", async () => {
  vi.mocked(get_user_character).mockResolvedValue(main_character as never);
  const { html } = await open_page();

  expect(html).toContain('id="objective"');
  expect(html).not.toContain(NO_MAIN);
});
