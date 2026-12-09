// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
// The application page's activity partial: the character column (out of band)
// with each character's age and skill points, and the 90-day kills block, all
// from the API.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_application_activity = vi.fn();
vi.mock("@helpers/api.minmatar.org/applications", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/applications")>()),
  get_application_activity: (...args: unknown[]) => get_application_activity(...args),
}));

import ActivityPartial from "@/pages/partials/corporation_application_activity_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "recruiter" }).encode();
const URL =
  "http://localhost:4321/partials/corporation_application_activity_component/?corporation_id=98726134&application_id=12";
const DAY = 86_400_000;

function activity(overrides: Record<string, unknown> = {}) {
  return {
    characters: [
      { character_id: 2001, character_name: "Muryia Mordu", is_main: true, days_old: 3962, skill_points: 124_300_000 },
      { character_id: 2002, character_name: "Anteson Ranchel", is_main: false, days_old: null, skill_points: null },
    ],
    kills: 14,
    losses: 5,
    top_ship_name: "Hurricane",
    last_active_at: new Date(Date.now() - 3 * DAY - 3_600_000).toISOString(),
    synced_at: new Date(Date.now() - 2 * DAY - 3_600_000).toISOString(),
    ...overrides,
  };
}

function request(url = URL) {
  return { request: new Request(url, { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }) };
}

async function render(url = URL) {
  const container = await AstroContainer.create();
  return container.renderToString(ActivityPartial, request(url));
}

beforeEach(() => {
  get_application_activity.mockReset();
});

test("the column and the block come from the API", async () => {
  get_application_activity.mockResolvedValue(activity());
  const html = await render();

  expect(get_application_activity).toHaveBeenCalledWith(AUTH_TOKEN, 98726134, 12);
  expect(html).toMatch(/id="application-characters"[^>]*hx-swap-oob="true"|hx-swap-oob="true"[^>]*id="application-characters"/);
  expect(html.indexOf("Muryia Mordu")).toBeLessThan(html.indexOf("Anteson Ranchel"));
  expect(html).toContain("Main character");
  expect(html).toContain("Alt character");
  expect(html).toContain("3,962 days old · 124.3M skill points");
  expect(html).toContain("Kills / losses · 90 days");
  expect(html).toMatch(/Kills<\/dt>\s*<dd[^>]*>14</);
  expect(html).toMatch(/Losses<\/dt>\s*<dd[^>]*>5</);
  expect(html).toMatch(/Most flown ship<\/dt>\s*<dd[^>]*>Hurricane</);
  expect(html).toContain("3 days ago");
  expect(html).toMatch(/Data refreshed<\/dt>\s*<dd[^>]*>2 days ago</);
});

test("a character with no known age or skill points gets no line", async () => {
  get_application_activity.mockResolvedValue(activity());
  const html = await render();

  // One line, the main's; the alt's would be an empty "·" line.
  expect(html.match(/application-activity__line/g)).toHaveLength(1);
});

test("a part that isn't known is left out of the line", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [{ character_id: 2001, character_name: "Muryia Mordu", is_main: true, days_old: null, skill_points: 31_200_000 }],
    }),
  );
  const html = await render();

  expect(html).toContain("31.2M skill points");
  expect(html).not.toContain("days old");
});

test("no fetch time, no activity and no hull read as such", async () => {
  get_application_activity.mockResolvedValue(
    activity({ kills: 0, losses: 0, top_ship_name: null, last_active_at: null, synced_at: null }),
  );
  const html = await render();

  expect(html).not.toContain("Data refreshed");
  expect(html).toMatch(/Last active<\/dt>\s*<dd[^>]*>Not in 90 days</);
  expect(html).toMatch(/Most flown ship<\/dt>\s*<dd[^>]*>None</);
});

test("names in the link are never rendered", async () => {
  get_application_activity.mockResolvedValue(activity());
  const html = await render(`${URL}&characters=${encodeURIComponent('[[2001,"Invented Name"]]')}`);

  expect(html).not.toContain("Invented Name");
  expect(html).toContain("Muryia Mordu");
});

test("a refusal swaps nothing", async () => {
  get_application_activity.mockResolvedValue(null);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(ActivityPartial, request());

  expect(response.status).toBe(403);
});

test("a failed fetch offers a retry and leaves the page's column alone", async () => {
  get_application_activity.mockRejectedValue(new Error("Error fetching application activity: timeout"));
  const html = await render();

  expect(html).toContain("Error fetching application activity");
  expect(html).not.toContain("application-characters");
  expect(html).not.toContain("Kills / losses · 90 days");
});

test("a character with only an age gets a line without skill points", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [{ character_id: 2001, character_name: "Muryia Mordu", is_main: true, days_old: 12, skill_points: null }],
    }),
  );
  const html = await render();

  expect(html).toContain("12 days old");
  expect(html).not.toContain("skill points");
});

test("an applicant with no characters renders the block and no character names", async () => {
  get_application_activity.mockResolvedValue(activity({ characters: [] }));
  const html = await render();

  expect(html).toContain("Kills / losses · 90 days");
  expect(html).not.toContain("Main character");
  expect(html).not.toContain("Alt character");
  expect(html).not.toContain("application-activity__line");
});

test("character names are escaped", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [{ character_id: 2001, character_name: "<script>alert(1)</script>", is_main: true, days_old: null, skill_points: null }],
    }),
  );
  const html = await render();

  // The text is escaped (the raw string only appears inside attribute values).
  expect(html).toContain("&lt;script&gt;alert(1)&lt;/script&gt;");
});

test("a link without an application is refused without asking the API", async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(
    ActivityPartial,
    request("http://localhost:4321/partials/corporation_application_activity_component/?corporation_id=98726134"),
  );

  expect(response.status).toBe(403);
  expect(get_application_activity).not.toHaveBeenCalled();
});
