// Only those the API lets manage a fleet get its Edit page: another FC is
// refused up front instead of filling in the form and failing on save
// (#3450, FLT-5).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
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
vi.mock("@helpers/fetching/doctrines", () => ({ fetch_doctrine_options: vi.fn(async () => []) }));
vi.mock("@helpers/fetching/campaigns", () => ({ fetch_campaign_options: vi.fn(async () => []) }));
vi.mock("@helpers/fetching/voice_options", async (original) => ({
  ...(await original<typeof import("@helpers/fetching/voice_options")>()),
  fetch_voice_options: vi.fn(async () => []),
}));
vi.mock("@helpers/fetching/fleets", () => ({ fetch_fleet_by_id: vi.fn() }));
vi.mock("@helpers/notifications", () => ({ send_active_fleet_notification: vi.fn() }));

import Page from "../../src/pages/fleets/upcoming/edit/[fleet_id].astro";
import FormPartial from "../../src/pages/partials/fleet_form_component.astro";
import { fetch_fleet_by_id } from "@helpers/fetching/fleets";

const fleet = (can_manage: boolean) => ({
  id: 42,
  type: "training",
  objective: "Hold Amamake",
  description: "Briefing",
  start_time: new Date("2026-12-24T19:00:00Z"),
  fleet_commander_id: 2001,
  fleet_commander_name: "Another FC",
  location: "",
  audience: "",
  can_manage,
});

const open_page = async () => {
  const container = await AstroContainer.create();
  return container.renderToResponse(Page, {
    params: { fleet_id: "42" },
    request: new Request("http://localhost/fleets/upcoming/edit/42/"),
  });
};

beforeEach(() => {
  vi.mocked(fetch_fleet_by_id).mockReset();
});

test("an FC who can't manage the fleet is refused the Edit page", async () => {
  vi.mocked(fetch_fleet_by_id).mockResolvedValue(fleet(false) as never);
  const response = await open_page();
  expect(response.status).toBe(403);
});

test("the fleet's FC gets the edit form", async () => {
  vi.mocked(fetch_fleet_by_id).mockResolvedValue(fleet(true) as never);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(FormPartial, {
    request: new Request("http://localhost/partials/fleet_form_component/?fleet_id=42"),
  });
  expect(response.status).toBe(200);
  expect(await response.text()).toContain('id="objective"');
});

test("the edit form's retry partial refuses them too", async () => {
  vi.mocked(fetch_fleet_by_id).mockResolvedValue(fleet(false) as never);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(FormPartial, {
    request: new Request("http://localhost/partials/fleet_form_component/?fleet_id=42"),
  });
  expect(response.status).toBe(403);
});
