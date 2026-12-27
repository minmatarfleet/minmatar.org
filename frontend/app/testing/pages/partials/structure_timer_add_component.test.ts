/**
 * The Add a timer dialog for a pilot without the Alliance-wide timers
 * feature: an ally taking part in a campaign adds timers to that campaign
 * from its page, and only to it.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
  can: () => false,
}));
vi.mock("@helpers/api.minmatar.org/campaigns", () => ({
  get_campaign: vi.fn(),
  get_campaigns: vi.fn(async () => []),
}));
vi.mock("@helpers/api.minmatar.org/structures", async (original) => ({
  TimerAlreadyReportedError: (await original<typeof import("@helpers/api.minmatar.org/structures")>()).TimerAlreadyReportedError,
  create_structure_timer: vi.fn(async () => ({ id: 9 })),
  verify_structure_timer: vi.fn(),
}));
vi.mock("@helpers/api.minmatar.org/universe", () => ({
  match_universe_structures: vi.fn(async () => null),
}));

import Partial from "../../../src/pages/partials/structure_timer_add_component.astro";
import { get_campaign } from "@helpers/api.minmatar.org/campaigns";
import { create_structure_timer, TimerAlreadyReportedError } from "@helpers/api.minmatar.org/structures";

const PASTE = "Mercenary Den\n102 km\nSec. 5,0\nReinforced until 2026.12.02 00:44:05";

const post = async (fields: Record<string, string>) => {
  const body = new URLSearchParams(fields);
  const container = await AstroContainer.create();
  return container.renderToResponse(Partial, {
    request: new Request("http://localhost/partials/structure_timer_add_component/", {
      method: "POST",
      body,
      headers: { "content-type": "application/x-www-form-urlencoded" },
    }),
  });
};

beforeEach(() => {
  vi.mocked(get_campaign).mockReset();
  vi.mocked(create_structure_timer).mockClear();
});

test("a participant's Next goes on to Check", async () => {
  vi.mocked(get_campaign).mockResolvedValue({ id: 4, slug: "war", name: "War", can_add_timer: true } as never);
  const response = await post({ go: "check", text: PASTE, campaign_slug: "war" });
  expect(response.status).toBe(200);
  const html = await response.text();
  expect(html).toContain('name="system_name"');
  expect(html).toContain('value="Mercenary Den"');
});

test("entering it by hand goes on to Check", async () => {
  vi.mocked(get_campaign).mockResolvedValue({ id: 4, slug: "war", name: "War", can_add_timer: true } as never);
  const response = await post({ go: "by_hand", text: "", campaign_slug: "war" });
  expect(response.status).toBe(200);
  expect(await response.text()).toContain('name="system_name"');
});

test("the owner step offers only the campaign, and Send goes to it", async () => {
  // A timer still to come: one more than an hour gone is refused (#3451).
  const timer = new Date(Date.now() + 20 * 3_600_000).toISOString();
  vi.mocked(get_campaign).mockResolvedValue({ id: 4, slug: "war", name: "War", can_add_timer: true } as never);
  const owner = await post({
    go: "owner", campaign_slug: "war", structure_type: "mercenary_den", state: "armor",
    system_name: "Amamake", name: "Mercenary Den", timer,
  });
  const html = await owner.text();
  expect(html).toContain(">War</option>");
  expect(html).not.toContain("No campaign");

  const sent = await post({
    go: "send", campaign_slug: "war", campaign_id: "", structure_type: "mercenary_den", state: "armor",
    system_name: "Amamake", name: "Mercenary Den", timer, corporation_name: "Enemy Corp",
  });
  expect(sent.status).toBe(200);
  expect(vi.mocked(create_structure_timer).mock.calls[0][1]).toMatchObject({ campaign_id: 4 });
});

test("sending a timer that is already on the board says Already reported and links to it", async () => {
  const timer = new Date(Date.now() + 20 * 3_600_000).toISOString();
  vi.mocked(get_campaign).mockResolvedValue({ id: 4, slug: "war", name: "War", can_add_timer: true } as never);
  vi.mocked(create_structure_timer).mockRejectedValueOnce(new TimerAlreadyReportedError({ id: 77 } as never));
  const response = await post({
    go: "send", campaign_slug: "war", campaign_id: "", structure_type: "mercenary_den", state: "armor",
    system_name: "Amamake", name: "Mercenary Den", timer, corporation_name: "Enemy Corp",
  });
  expect(response.status).toBe(200);
  expect(response.headers.get("HX-Trigger")).toBeNull();
  const html = await response.text();
  expect(html).toContain("Already reported.");
  expect(html).toContain('href="/campaigns/war/#timer-77"');
  expect(html).not.toContain("Timer added");
});

test("the check step refuses a timer that is already over", async () => {
  vi.mocked(get_campaign).mockResolvedValue({ id: 4, slug: "war", name: "War", can_add_timer: true } as never);
  const response = await post({
    go: "owner", campaign_slug: "war", structure_type: "mercenary_den", state: "armor",
    system_name: "Amamake", name: "Mercenary Den", timer: "2020-01-01T00:00:00.000Z",
  });
  const html = await response.text();
  expect(html).toContain("That timer is in the past");
  expect(html).not.toContain(">War</option>");
});

test("without a campaign the pilot takes part in, it is refused", async () => {
  vi.mocked(get_campaign).mockResolvedValue({ id: 4, slug: "war", name: "War", can_add_timer: false } as never);
  expect((await post({ go: "check", text: PASTE, campaign_slug: "war" })).status).toBe(403);
  expect((await post({ go: "check", text: PASTE, campaign_slug: "" })).status).toBe(403);
});
