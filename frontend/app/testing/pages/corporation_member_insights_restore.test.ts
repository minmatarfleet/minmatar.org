// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
// "Take off leave" says where the pilot goes: back on trial when they went on
// leave from trial (#3512), active otherwise.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_corporation_member_insights = vi.fn();
vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_member_insights: (...args: unknown[]) => get_corporation_member_insights(...args),
}));

import MemberInsights from "@/pages/partials/corporation_member_insights_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL =
  "http://localhost:4321/partials/corporation_member_insights_component/?corporation_id=98000001&character_id=4001&name=Vosk%20Arran";

function insights(community_status: string, restore_status: string | null) {
  return {
    corporation_ticker: "FOSFO",
    on_trial: false,
    can_promote: false,
    community_status,
    status_actions: restore_status ? ["restore"] : [],
    restore_status,
    trial: null,
    compare: null,
    academy: false,
    ships: { fleets: 0, doctrine_fleets: 0, helpful_fleets: 0, rows: [] },
    kills: { total: 0, solo: 0, small_gang: 0, last_kill_at: null, rows: [] },
  };
}

async function render() {
  const container = await AstroContainer.create();
  return container.renderToString(MemberInsights, {
    request: new Request(URL, { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
  });
}

beforeEach(() => {
  get_corporation_member_insights.mockReset();
});

test("a pilot who went on leave from trial goes back to trial", async () => {
  get_corporation_member_insights.mockResolvedValue(insights("on_leave", "trial"));
  const html = await render();

  expect(html).toContain("Back to trial");
  expect(html).toContain("Take Vosk Arran off leave and back on trial? Promote them separately.");
  expect(html).not.toContain("set them active");
});

test("a member who went on leave from active is set active", async () => {
  get_corporation_member_insights.mockResolvedValue(insights("on_leave", "active"));
  const html = await render();

  expect(html).toContain("Take off leave");
  expect(html).toContain("Take Vosk Arran off leave and set them active?");
  expect(html).not.toContain("Back to trial");
});

test("alumni keep their own restore label", async () => {
  get_corporation_member_insights.mockResolvedValue(insights("alumni", "active"));
  const html = await render();

  expect(html).toContain("Restore to active");
  expect(html).not.toContain("Back to trial");
});
