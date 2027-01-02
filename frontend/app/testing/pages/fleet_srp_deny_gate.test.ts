// `srp.fleet_deny` has a custom legacy check, so can(gates, 'srp.fleet_deny')
// throws and the finished-fleet page returned 500 for every viewer (451cefc53).
// Both places that read the gate must go through can_custom: these tests render
// them with the real gate helpers and fail if either calls can() on it again.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { GateContext } from "@helpers/gates";

const viewer = vi.hoisted(() => ({ features: [] as string[] }));

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
// Only the lookup is replaced: can() and can_custom() are the real ones.
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async (): Promise<GateContext> => ({
    user_id: 1,
    features: viewer.features,
    legacy_permissions: [],
    is_superuser: false,
    gate_source: "features",
    is_alliance_member: false, led_corporations: [], led_tribe_groups: [],
  }),
}));
vi.mock("@helpers/api.minmatar.org/srp", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/srp")>()),
  get_fleet_srp_review: vi.fn(async () => ({ can_review_fleet: false, items: [] })),
}));
vi.mock("@helpers/fetching/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/fetching/fleets")>()),
  fetch_fleet_access: vi.fn(async () => ({
    fleet: {
      id: 42,
      type: "training",
      objective: "Hold Amamake",
      description: "Briefing",
      start_time: new Date("2026-12-12T19:00:00Z"),
      fleet_commander_id: 2001,
      fleet_commander_name: "An FC",
      location: "",
      audience: "",
      tracking: null,
    },
    restricted: null,
  })),
}));
vi.mock("@helpers/fetching/fleet_scheduling", () => ({ can_schedule_fleets: vi.fn(async () => false) }));
vi.mock("@helpers/fetching/characters", () => ({ get_user_character: vi.fn(async () => null) }));
vi.mock("@helpers/fetching/combatlog", () => ({ get_fleet_combatlogs: vi.fn(async () => []) }));
vi.mock("@helpers/api.minmatar.org/tribes", () => ({ get_tribe_group: vi.fn(async () => null) }));
vi.mock("@helpers/api.minmatar.org/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fleets")>()),
  get_fleets_metrics: vi.fn(async () => []),
  get_fleet_commander_metrics: vi.fn(async () => []),
  get_fleet_composition: vi.fn(async () => []),
}));

import HistoryPage from "../../src/pages/fleets/history/[fleet_id].astro";
import ReviewPartial from "../../src/pages/partials/fleet_srp_review_component.astro";
import { get_fleet_srp_review } from "@helpers/api.minmatar.org/srp";

const render_page = async () => {
  const container = await AstroContainer.create();
  return container.renderToResponse(HistoryPage, {
    params: { fleet_id: "42" },
    request: new Request("http://localhost/fleets/history/42/"),
  });
};

const render_partial = async () => {
  const container = await AstroContainer.create();
  return container.renderToResponse(ReviewPartial, {
    request: new Request("http://localhost/partials/fleet_srp_review_component/?fleet_id=42"),
  });
};

beforeEach(() => {
  viewer.features = ["fleets.view"];
  vi.mocked(get_fleet_srp_review).mockClear();
});

describe("srp.fleet_deny on the finished-fleet page and its SRP review partial", () => {
  it("renders the history page for a viewer without the gate instead of throwing", async () => {
    const response = await render_page();
    expect(response.status).toBe(200);
    expect(get_fleet_srp_review).not.toHaveBeenCalled();
  });

  it("asks the backend for the review when the viewer has srp.fleet_deny", async () => {
    viewer.features = ["fleets.view", "srp.fleet_deny"];
    const response = await render_page();
    expect(response.status).toBe(200);
    expect(get_fleet_srp_review).toHaveBeenCalledOnce();
  });

  it("refuses the review partial to a viewer who can review nothing, without throwing", async () => {
    const response = await render_partial();
    expect(response.status).toBe(403);
  });

  it("serves the review partial to a viewer with srp.fleet_deny", async () => {
    viewer.features = ["srp.fleet_deny"];
    const response = await render_partial();
    expect(response.status).toBe(200);
    expect(get_fleet_srp_review).toHaveBeenCalledOnce();
  });

  it.each(["src/pages/fleets/history/[fleet_id].astro", "src/pages/partials/fleet_srp_review_component.astro"])(
    "%s never reads srp.fleet_deny with can()",
    (file) => {
      const source = readFileSync(file, "utf8");
      expect(source).not.toMatch(/\bcan\(\s*\w+\s*,\s*['"]srp\.fleet_deny['"]/);
    },
  );
});
