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
      {
        character_id: 2001,
        character_name: "Muryia Mordu",
        is_main: true,
        days_old: 3962,
        skill_points: 124_300_000,
        minmatar_standing: null,
        security_status: null,
        cyno_types: [],
      },
      {
        character_id: 2002,
        character_name: "Anteson Ranchel",
        is_main: false,
        days_old: null,
        skill_points: null,
        minmatar_standing: null,
        security_status: null,
        cyno_types: [],
      },
    ],
    kills: 14,
    solo: 4,
    small_gang: 6,
    fleet: 4,
    losses: 5,
    top_ship_type_id: 24702,
    top_ship_name: "Hurricane",
    top_space: { region_name: "Heimatar", space_type: "lowsec" },
    timezone: { brackets: [], source: null, secondary: [], weekend: [] },
    active_tz: { start_hour: 18, end_hour: 22, bracket: "EUTZ" },
    weekly_activity: [0, 1, 2, 0, 1, 3, 2, 1, 0, 2, 1, 3, 3],
    last_active_at: new Date(Date.now() - 3 * DAY - 3_600_000).toISOString(),
    synced_at: new Date(Date.now() - 2 * DAY - 3_600_000).toISOString(),
    sync_warning: null,
    corp_history_12m_count: 0,
    corp_history_synced_at: null,
    militia_stint: null,
    fleet_stint: null,
    discord_thread_url: null,
    transferred_at: null,
    nudges_paused_until: null,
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
  expect(html).toContain('href="https://zkillboard.com/character/2001/"');
  expect(html).toContain('href="https://zkillboard.com/character/2002/"');
  expect(html).toContain('aria-label="Muryia Mordu — zKillboard"');
  expect(html).toContain('aria-label="Anteson Ranchel — zKillboard"');
  expect(html).toContain("zKillboard");
  expect(html).toContain("3,962 days old · 124.3M skill points");
  expect(html).toContain("Kills / losses · 90 days");
  expect(html).toContain("stat-card");
  expect(html).toMatch(/Kills<\/p>\s*<p[^>]*>14</);
  expect(html).toMatch(/Losses<\/p>\s*<p[^>]*>5</);
  expect(html).toMatch(/Most flown ship<\/dt>\s*<dd[^>]*>[\s\S]*Hurricane/);
  expect(html).toContain("Heimatar · Lowsec");
  expect(html).toContain("18–22 EVE time · EUTZ");
  expect(html).toContain("4 solo · 6 small gang · 4 fleet");
  expect(html).toContain("data-chart=");
  expect(html).toContain("3 days ago");
  expect(html).toMatch(/Data refreshed<\/dt>\s*<dd[^>]*>2 days ago</);
});

test("uses TimezoneTags when the applicant has a stored timezone", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      timezone: { brackets: ["EUTZ", "USTZ"], source: "activity", secondary: ["USTZ"], weekend: [] },
      active_tz: { start_hour: 18, end_hour: 22, bracket: "EUTZ" },
    }),
  );
  const html = await render();

  expect(html).toContain("tz-tags");
  expect(html).toContain(">EUTZ<");
  expect(html).toContain(">USTZ<");
  expect(html).not.toContain("18–22 EVE time");
});

test("formats Pochven space and UTC window without bracket", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      top_space: { region_name: null, space_type: "pochven" },
      active_tz: { start_hour: 2, end_hour: 6, bracket: null },
    }),
  );
  const html = await render();

  expect(html).toContain("Pochven");
  expect(html).toContain("02–06 EVE time");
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
    activity({ kills: 0, losses: 0, top_ship_type_id: null, top_ship_name: null, last_active_at: null, synced_at: null }),
  );
  const html = await render();

  expect(html).not.toContain("Data refreshed");
  expect(html).toMatch(/Last active<\/dt>\s*<dd[^>]*>Not in 90 days</);
  expect(html).toMatch(/Most flown ship<\/dt>\s*<dd[^>]*>None</);
});

test("a hull whose type isn't stored shows its icon as an unknown ship, not None", async () => {
  get_application_activity.mockResolvedValue(activity({ kills: 5, top_ship_type_id: 24702, top_ship_name: null }));
  const html = await render();

  expect(html).toContain("types/24702/");
  expect(html).toMatch(/Most flown ship<\/dt>\s*<dd[^>]*>[\s\S]*Unknown ship[\s\S]*?<\/dd>/);
  expect(html).not.toMatch(/Most flown ship<\/dt>\s*<dd[^>]*>None</);
});

test("no activity in 13 weeks shows the count without an empty chart", async () => {
  get_application_activity.mockResolvedValue(
    activity({ kills: 0, losses: 0, weekly_activity: Array(13).fill(0), top_ship_type_id: null, top_ship_name: null }),
  );
  const html = await render();

  expect(html).toContain("0/13 wks");
  expect(html).not.toContain("<canvas");
});

test("the activity panel is a region named by its heading", async () => {
  get_application_activity.mockResolvedValue(activity());
  const html = await render();

  expect(html).toMatch(/role="region"[^>]*aria-labelledby="application-activity-title"|aria-labelledby="application-activity-title"[^>]*role="region"/);
  expect(html).toContain('id="application-activity-title"');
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

test("renders plain Minmatar standing and sec status, flagging only at -5.0 or below", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [
        {
          character_id: 2001,
          character_name: "Muryia Mordu",
          is_main: true,
          days_old: 1600,
          skill_points: 124_300_000,
          minmatar_standing: -3.4,
          security_status: -5.2,
        },
      ],
    }),
  );
  const html = await render();

  expect(html).toContain("Minmatar -3.40");
  expect(html).toContain("Sec -5.2");
  expect(html).not.toContain("FW blocked");
  expect(html).toContain("fleet-red");
  expect(html).toContain("tag--outline");
  expect(html).not.toContain("--transparent");
});

test("renders private cyno tags per character when provided", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [
        {
          character_id: 2001,
          character_name: "Muryia Mordu",
          is_main: true,
          days_old: 1600,
          skill_points: 124_300_000,
          minmatar_standing: null,
          security_status: null,
          cyno_types: [],
        },
        {
          character_id: 2002,
          character_name: "Cyno Alt",
          is_main: false,
          days_old: 300,
          skill_points: 12_000_000,
          minmatar_standing: null,
          security_status: null,
          cyno_types: ["hard", "covert"],
        },
        {
          character_id: 2003,
          character_name: "Indy Alt",
          is_main: false,
          days_old: 100,
          skill_points: 1_500_000,
          minmatar_standing: null,
          security_status: null,
          cyno_types: ["indy"],
        },
      ],
    }),
  );
  const html = await render();

  expect(html).toContain("Hard cyno");
  expect(html).toContain("Covert cyno");
  expect(html).toContain("Indy cyno");
});

test("sync warning stays hidden when healthy and appears only when unsynced or suspended", async () => {
  get_application_activity.mockResolvedValue(activity({ sync_warning: null }));
  expect(await render()).not.toContain('role="note"');

  // One character not fetched yet while another has kills: the note must not
  // contradict the figures shown below it.
  get_application_activity.mockResolvedValue(activity({ sync_warning: "unsynced", synced_at: null, kills: 2 }));
  const unsynced = await render();
  expect(unsynced).toContain("A character hasn&#39;t synced yet; figures may be incomplete.");
  expect(unsynced).not.toContain("Not synced yet");

  get_application_activity.mockResolvedValue(activity({ sync_warning: "token_suspended" }));
  expect(await render()).toContain("A character&#39;s login has lapsed; figures may be incomplete.");
});

// Newest first, as the API sends them: a Minmatar militia stint after an older
// Amarr militia one, and corporations the site has no name for.
// The main's latest militia and Minmatar Fleet stints, as the API picks them.
function stint(faction_code: string, start_date: string, end_date: string | null, corporation_id = 1000179) {
  return { faction_code, corporation_id, start_date, end_date };
}
const AMARR = stint("amarr_militia", "2024-10-31T00:00:00Z", "2025-08-01T00:00:00Z");
const FLEET = stint("minmatar_fleet", "2026-06-01T00:00:00Z", null, 98726134);
const SYNCED = new Date(Date.now() - 2 * DAY - 3_600_000).toISOString();

/** The out-of-band corp history card, or "" when it isn't rendered. */
function corp_card(html: string): string {
  const start = html.indexOf('id="application-corp-history"');
  if (start === -1) return "";
  const end = html.indexOf('id="application-activity"', start);
  return html.slice(start, end === -1 ? undefined : end);
}

const MAIN_SECOND = [
  {
    character_id: 2002,
    character_name: "Anteson Ranchel",
    is_main: false,
    days_old: null,
    skill_points: null,
    minmatar_standing: null,
    security_status: null,
    cyno_types: [],
  },
  {
    character_id: 2001,
    character_name: "Muryia Mordu",
    is_main: true,
    days_old: 3962,
    skill_points: 124_300_000,
    minmatar_standing: null,
    security_status: null,
    cyno_types: [],
  },
];

const count = (text: string, needle: string) => text.split(needle).length - 1;

test("renders Discord thread metadata when present", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      militia_stint: AMARR,
      corp_history_12m_count: 2,
      discord_thread_url: "https://discord.com/channels/1041384161505722368/999999",
      transferred_at: new Date(Date.now() - 2 * DAY).toISOString(),
    }),
  );
  const html = await render();

  expect(html).toContain('id="application-activity-meta"');
  expect(html).toContain("Open Discord thread");
  expect(html).toContain("Transferred 2 days ago");
});

test("corp history card: the EveWho link is the main's, not an alt's", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: MAIN_SECOND, militia_stint: AMARR, corp_history_12m_count: 4 }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/hx-swap-oob="true"/);
  expect(card).toContain("Corporation &amp; militia history");
  expect(card).toContain("4 corps in last 12 months");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("evewho.com/character/2002");
  expect(card).toMatch(/>\s*EveWho\s*</);
  expect(card).toContain('aria-label="Muryia Mordu — EveWho"');
});

test("corp history card: the EveWho link is styled exactly like the zKillboard link", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 2, corp_history_synced_at: SYNCED }));
  const html = await render();
  const link_class = (pattern: RegExp) => html.match(pattern)?.[1] ?? "";
  const evewho = link_class(/<a[^>]*href="https:\/\/evewho\.com[^"]*"[^>]*class="([^"]*)"/);
  const zkill = link_class(/<a[^>]*href="https:\/\/zkillboard\.com[^"]*"[^>]*class="([^"]*)"/);

  expect(evewho).toContain("application-activity__muted");
  expect(evewho).toBe(zkill);
});

test("corp history card: no corporation ids or stint start dates", async () => {
  get_application_activity.mockResolvedValue(
    activity({ militia_stint: { ...AMARR, corporation_id: 98999002 }, fleet_stint: FLEET, corp_history_12m_count: 3 }),
  );
  const card = corp_card(await render());

  expect(card).not.toBe("");
  expect(card).not.toContain("98999002");
  expect(card).not.toContain("98726134");
  expect(card).not.toContain("Oct 2024");
  expect(card).not.toContain('role="listitem"');
});

test("corp history card: the militia stint shows its faction and the month it ended", async () => {
  get_application_activity.mockResolvedValue(activity({ militia_stint: AMARR, corp_history_12m_count: 3 }));
  const card = corp_card(await render());

  expect(card).toMatch(/class="tag tag--outline[^"]*"[^>]*>Amarr Militia<\/span>/);
  expect(card).toContain("until Aug 2025");
  expect(card).not.toContain("Present");
  expect(card).not.toContain("Minmatar Fleet");
});

test("corp history card: a militia stint still current reads Present", async () => {
  get_application_activity.mockResolvedValue(
    activity({ militia_stint: stint("minmatar_militia", "2026-03-01T00:00:00Z", null, 1000182), corp_history_12m_count: 2 }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/class="tag tag--outline[^"]*"[^>]*>Minmatar Militia<\/span>/);
  expect(card).toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: Amarr militia still enlisted reads Present", async () => {
  get_application_activity.mockResolvedValue(
    activity({ militia_stint: { ...AMARR, end_date: null }, corp_history_12m_count: 1 }),
  );
  const card = corp_card(await render());

  expect(count(card, ">Amarr Militia</span>")).toBe(1);
  expect(card).toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: never synced shows 'History not synced yet' and the EveWho link", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 0, corp_history_synced_at: null }));
  const card = corp_card(await render());

  expect(card).toContain("Corporation &amp; militia history");
  expect(card).toMatch(/History not synced yet<\/small>[\s\S]*?aria-hidden="true"[^>]*>·<\/small>/);
  expect(count(card, "·")).toBe(2);
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("in last 12 months");
  expect(card).not.toContain("updated");
  expect(card).not.toContain("tag--outline");
});

test("corp history card: a count of 0 reads not synced even with a sync time", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 0, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  expect(card).toContain("History not synced yet");
  expect(card).not.toContain("updated");
});

test("corp history card: synced shows the count and when it was updated", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 3, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  expect(card).toContain("3 corps in last 12 months");
  expect(card).toContain("updated 2 days ago");
  expect(card).not.toContain("History not synced yet");
  expect(card.indexOf("3 corps in last 12 months")).toBeLessThan(card.indexOf("updated 2 days ago"));
  expect(card.indexOf("updated 2 days ago")).toBeLessThan(card.indexOf("evewho.com"));
});

test("corp history card: synced today reads updated today, in lower case", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history_12m_count: 1, corp_history_synced_at: new Date(Date.now() - 3_600_000).toISOString() }),
  );
  const card = corp_card(await render());
  expect(card).toContain("updated today");
  expect(card).not.toContain("updated Today");
});

test("corp history card: history without a sync time shows the count without 'updated'", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 2, corp_history_synced_at: null }));
  const card = corp_card(await render());

  expect(card).toContain("2 corps in last 12 months");
  expect(card).not.toContain("updated");
  expect(card).not.toContain("History not synced yet");
});

test("corp history card: no militia or FL33T stint shows the count and link, no tags", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 1, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  expect(card).toContain("1 corp in last 12 months");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("tag--outline");
  expect(card).not.toContain("Militia");
  expect(card).not.toContain("until");
  expect(card).not.toContain("Present");
});

test("corp history card: a FL33T stint alone shows one Minmatar Fleet tag", async () => {
  get_application_activity.mockResolvedValue(
    activity({ fleet_stint: { ...FLEET, end_date: "2026-06-01T00:00:00Z", start_date: "2026-01-01T00:00:00Z" }, corp_history_12m_count: 3 }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/class="tag tag--outline[^"]*"[^>]*>Minmatar Fleet<\/span>/);
  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card).toContain("until Jun 2026");
  expect(card).not.toContain("Militia");
  expect(card).not.toContain("Present");
});

test("corp history card: a FL33T stint still current reads Present", async () => {
  get_application_activity.mockResolvedValue(activity({ fleet_stint: FLEET, corp_history_12m_count: 2 }));
  const card = corp_card(await render());

  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card).toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: militia and FL33T stints show both tags, militia first", async () => {
  get_application_activity.mockResolvedValue(
    activity({ militia_stint: AMARR, fleet_stint: FLEET, corp_history_12m_count: 4 }),
  );
  const card = corp_card(await render());

  expect(count(card, ">Amarr Militia</span>")).toBe(1);
  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card.indexOf(">Amarr Militia</span>")).toBeLessThan(card.indexOf(">Minmatar Fleet</span>"));
  expect(card).toContain("until Aug 2025");
  expect(card).toContain("Present");
  expect(card.indexOf("until Aug 2025")).toBeLessThan(card.indexOf("Present"));
});

test("corp history card: a count with no stints shows the count and no tags", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history_12m_count: 5, corp_history_synced_at: SYNCED, militia_stint: null, fleet_stint: null }),
  );
  const card = corp_card(await render());

  expect(card).toContain("5 corps in last 12 months");
  expect(card).not.toContain("tag--outline");
  expect(card).not.toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: a response without the history fields reads not synced, with no tags", async () => {
  const response: Record<string, unknown> = activity();
  for (const key of ["corp_history_12m_count", "corp_history_synced_at", "militia_stint", "fleet_stint"]) delete response[key];
  get_application_activity.mockResolvedValue(response);
  const card = corp_card(await render());

  expect(card).toContain("History not synced yet");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("tag--outline");
  expect(card).not.toContain("undefined");
});

test("corp history card: a failed fetch swaps no card", async () => {
  get_application_activity.mockRejectedValue(new Error("Error fetching application activity: timeout"));
  const html = await render();

  expect(html).not.toContain('id="application-corp-history"');
  expect(html).not.toContain("evewho.com");
});

test("corp history card: no card without a main character", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: [MAIN_SECOND[0]], militia_stint: AMARR, corp_history_12m_count: 3 }),
  );
  const html = await render();

  expect(html).not.toContain('id="application-corp-history"');
  expect(html).not.toContain("evewho.com");
  expect(html).not.toContain("corps in last 12 months");
  expect(html).not.toContain("Amarr Militia");
});

// Try-to-break-it pass (verify-feature).

test("corp history card: an unknown *_militia code renders no raw code and no empty tag", async () => {
  get_application_activity.mockResolvedValue(
    activity({ militia_stint: stint("angel_militia", "2026-05-01T00:00:00Z", null, 1000999), corp_history_12m_count: 1 }),
  );
  const card = corp_card(await render());

  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("angel_militia");
  expect(card).not.toContain("tag--outline");
  expect(card).not.toContain("Present");
});

test("corp history card: an end date on the last second of a month reads that month in UTC", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      militia_stint: stint("minmatar_militia", "2025-06-01T00:00:00Z", "2026-03-31T23:59:59Z", 1000182),
      corp_history_12m_count: 2,
    }),
  );
  const card = corp_card(await render());

  expect(card).toContain("until Mar 2026");
  expect(card).not.toContain("until Apr 2026");
});

test("corp history card: with two characters flagged main, the link is the first main's", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [MAIN_SECOND[0], MAIN_SECOND[1], { ...MAIN_SECOND[1], character_id: 2003, character_name: "Second Main" }],
    }),
  );
  const card = corp_card(await render());

  expect(count(card, 'href="https://evewho.com/character/')).toBe(1);
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("evewho.com/character/2003");
});

test("corp history card: the EveWho link opens in a new tab and the separators are hidden from screen readers", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 1, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  expect(card).toContain("1 corp in last 12 months");
  expect(card).toMatch(/<a[^>]*href="https:\/\/evewho\.com\/character\/2001"[^>]*target="_blank"|<a[^>]*target="_blank"[^>]*href="https:\/\/evewho\.com\/character\/2001"/);
  expect(count(card, "·")).toBe(3);
  expect(card.match(/aria-hidden="true"[^>]*>·</g)?.length).toBe(3);
});

test("corp history card: each separator wraps with the item after it, never left at a line's end", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 3, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  // Each "·" opens its own flex-inline group with the item that follows, so a wrap moves them together.
  expect(card).toMatch(/<div class="flex-inline[^"]*"[^>]*>\s*<small[^>]*aria-hidden="true"[^>]*>·<\/small>\s*<small[^>]*>updated 2 days ago<\/small>\s*<\/div>/);
  expect(card).toMatch(/<div class="flex-inline[^"]*"[^>]*>\s*<small[^>]*aria-hidden="true"[^>]*>·<\/small>\s*<small[^>]*>\s*<a[^>]*evewho\.com/);
  expect(card).not.toMatch(/months<\/small>\s*<small[^>]*aria-hidden="true"/);
});

test("corp history card: the separator that starts a wrapped line is clipped, every item starts with one", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 3, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  // The row sits in a clip and is pulled left by one separator, so the "·" opening any line is hidden.
  expect(card).toMatch(/class="\[ application-activity__meta \]"[^>]*>\s*<div class="flex-inline \[ items-center application-activity__meta-row \]/);
  const separators = card.match(/<small class="\[ application-activity__muted application-activity__separator \]"[^>]*aria-hidden="true"[^>]*>·<\/small>/g) ?? [];
  expect(separators.length).toBe(3);
  // The first item opens with its separator too, so the first line starts like every other.
  expect(card).toMatch(/application-activity__separator \]"[^>]*>·<\/small>\s*<small[^>]*>3 corps in last 12 months<\/small>/);
});

test("corp history card: a main's name with quotes is escaped in the aria-label", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: [{ ...MAIN_SECOND[1], character_name: 'Jo "Q" O\'Neil <b>' }] }),
  );
  const card = corp_card(await render());

  // The quotes are escaped, so the name can't close the attribute; a "<" inside a quoted attribute is inert.
  expect(card).toContain('aria-label="Jo &quot;Q&quot; O\'Neil <b> — EveWho"');
  expect(card).not.toMatch(/>\s*<b>/);
});

// Try-to-break-it pass 2 (verify-feature).

test("corp history card: synced yesterday reads updated yesterday, in lower case", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history_12m_count: 2, corp_history_synced_at: new Date(Date.now() - DAY - 3_600_000).toISOString() }),
  );
  const card = corp_card(await render());

  expect(card).toContain("updated yesterday");
  expect(card).not.toContain("updated Yesterday");
});

test("corp history card: a sync time in the future (clock skew) reads updated today, never negative", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history_12m_count: 2, corp_history_synced_at: new Date(Date.now() + 2 * DAY).toISOString() }),
  );
  const card = corp_card(await render());

  expect(card).toContain("updated today");
  expect(card).not.toMatch(/-\d+ days/);
});

test("corp history card: a current militia and an ended FL33T stint keep their own end labels", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      militia_stint: stint("minmatar_militia", "2026-03-01T00:00:00Z", null, 1000182),
      fleet_stint: stint("minmatar_fleet", "2025-01-01T00:00:00Z", "2026-03-01T00:00:00Z", 98726134),
      corp_history_12m_count: 2,
    }),
  );
  const card = corp_card(await render());

  const militia = card.indexOf(">Minmatar Militia</span>");
  const fleet = card.indexOf(">Minmatar Fleet</span>");
  expect(militia).toBeGreaterThan(-1);
  expect(fleet).toBeGreaterThan(militia);
  const present = card.indexOf("Present");
  const until = card.indexOf("until Mar 2026");
  expect(present).toBeGreaterThan(militia);
  expect(present).toBeLessThan(fleet);
  expect(until).toBeGreaterThan(fleet);
  expect(count(card, "Present")).toBe(1);
});

test("corp history card: a count above 1 is plural", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 12, corp_history_synced_at: SYNCED }));
  const card = corp_card(await render());

  expect(card).toContain("12 corps in last 12 months");
});

test("corp history card: the end month is EVE time whatever the server's timezone", async () => {
  const previous = process.env.TZ;
  try {
    process.env.TZ = "America/Los_Angeles";
    get_application_activity.mockResolvedValue(
      activity({ militia_stint: stint("amarr_militia", "2025-01-01T00:00:00Z", "2026-04-01T02:00:00Z"), corp_history_12m_count: 2 }),
    );
    expect(corp_card(await render())).toContain("until Apr 2026");

    process.env.TZ = "Pacific/Auckland";
    get_application_activity.mockResolvedValue(
      activity({ militia_stint: stint("amarr_militia", "2025-01-01T00:00:00Z", "2026-03-31T20:00:00Z"), corp_history_12m_count: 2 }),
    );
    expect(corp_card(await render())).toContain("until Mar 2026");
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
});

test("corp history card: an unparseable end date doesn't print a blank or Invalid month", async () => {
  get_application_activity.mockResolvedValue(
    activity({ militia_stint: stint("amarr_militia", "2025-01-01T00:00:00Z", "not-a-date"), corp_history_12m_count: 2 }),
  );
  const card = corp_card(await render());

  expect(card).not.toContain("Invalid");
  expect(card).not.toMatch(/until\s*</);
});

test("corp history card: the main's name with an ampersand reads once in the label, escaped", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: [{ ...MAIN_SECOND[1], character_name: "Tom & Jerry" }], corp_history_12m_count: 1 }),
  );
  const card = corp_card(await render());

  // Astro writes "&" in attributes as "&amp;"; escaped once, not twice.
  expect(card).toContain('aria-label="Tom &amp; Jerry — EveWho"');
  expect(card).not.toMatch(/&(amp;|#38;)(amp;|#38;)/);
});

test("corp history card: a faction code that names an Object property renders no tag", async () => {
  for (const code of ["constructor", "toString", "__proto__", "hasOwnProperty"]) {
    get_application_activity.mockResolvedValue(
      activity({ militia_stint: stint(code, "2026-01-01T00:00:00Z", null), corp_history_12m_count: 1 }),
    );
    const card = corp_card(await render());

    expect(card, code).toContain('href="https://evewho.com/character/2001"');
    expect(card, code).not.toContain("tag--outline");
    expect(card, code).not.toContain("native code");
    expect(card, code).not.toContain("Present");
  }
});

test("corp history card: a count of 0 shows no tags even when stints are sent", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history_12m_count: 0, corp_history_synced_at: null, militia_stint: AMARR, fleet_stint: FLEET }),
  );
  const card = corp_card(await render());

  expect(card).toContain("History not synced yet");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("tag--outline");
});

test("corp history card: a refusal renders no card and no EveWho link", async () => {
  get_application_activity.mockResolvedValue(null);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(ActivityPartial, request());
  const body = await response.text();

  expect(response.status).toBe(403);
  expect(body).not.toContain('id="application-corp-history"');
  expect(body).not.toContain("evewho.com");
});

test("corp history card: one corp without a sync time is singular, with one separator", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history_12m_count: 1, corp_history_synced_at: null }));
  const card = corp_card(await render());

  expect(card).toContain("1 corp in last 12 months");
  expect(card).not.toContain("1 corps");
  expect(card).not.toContain("updated");
  expect(count(card, "·")).toBe(2);
});

test("corp history card: an unparseable FL33T end date shows the tag alone", async () => {
  get_application_activity.mockResolvedValue(
    activity({ fleet_stint: stint("minmatar_fleet", "2025-01-01T00:00:00Z", "garbage", 98726134), corp_history_12m_count: 2 }),
  );
  const card = corp_card(await render());

  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card).not.toContain("Invalid");
  expect(card).not.toMatch(/until\s*</);
  expect(card).not.toContain("Present");
});

test("renders nudges paused meta and drops unsafe Discord thread URLs", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      discord_thread_url: "javascript:alert(1)",
      nudges_paused_until: "2026-12-15T12:00:00Z",
    }),
  );
  const html = await render();

  expect(html).toContain('id="application-activity-meta"');
  expect(html).toContain("Nudges paused until");
  expect(html).not.toContain("Open Discord thread");
  expect(html).not.toContain("javascript:");
});
