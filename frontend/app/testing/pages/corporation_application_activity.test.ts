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
    corp_history: [],
    corp_history_12m_count: 0,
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
  expect(html).toContain("18–22 UTC · EUTZ");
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
  expect(html).not.toContain("18–22 UTC");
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
  expect(html).toContain("02–06 UTC");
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
const HISTORY = [
  {
    corporation_id: 1000182,
    corporation_name: "Tribal Liberation Force",
    start_date: "2026-03-01T00:00:00Z",
    end_date: null,
    faction_code: "minmatar_militia",
  },
  {
    corporation_id: 98999002,
    corporation_name: null,
    start_date: "2025-08-01T00:00:00Z",
    end_date: "2026-03-01T00:00:00Z",
    faction_code: null,
  },
  {
    corporation_id: 1000179,
    corporation_name: "24th Imperial Crusade",
    start_date: "2024-10-31T00:00:00Z",
    end_date: "2025-08-01T00:00:00Z",
    faction_code: "amarr_militia",
  },
];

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

test("renders Discord thread metadata when present", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: HISTORY,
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

test("corp history card: the EVE Who link is the main's, not an alt's", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: MAIN_SECOND, corp_history: HISTORY, corp_history_12m_count: 4 }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/hx-swap-oob="true"/);
  expect(card).toContain("Corporation &amp; militia history");
  expect(card).toContain("4 corps in last 12 months");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("evewho.com/character/2002");
  expect(card).toMatch(/>\s*EveWho\s*</);
  expect(card).not.toContain("Open EVE Who");
  expect(card).toContain('aria-label="Muryia Mordu — EveWho"');
});

test("corp history card: no corporation names, ids or stint dates", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history: HISTORY, corp_history_12m_count: 3 }));
  const card = corp_card(await render());

  expect(card).not.toBe("");
  expect(card).not.toContain("Corporation #");
  expect(card).not.toContain("98999002");
  expect(card).not.toContain("Tribal Liberation Force");
  expect(card).not.toContain("24th Imperial Crusade");
  expect(card).not.toContain('role="listitem"');
});

test("corp history card: an Amarr militia stint is shown over a more recent militia stint", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history: HISTORY, corp_history_12m_count: 3 }));
  const card = corp_card(await render());

  expect(card).toMatch(/class="tag tag--outline[^"]*"[^>]*>Amarr Militia<\/span>/);
  expect(card).not.toContain("Minmatar Militia");
  expect(card).toContain("until Aug 2025");
  expect(card).not.toContain("Present");
});

test("corp history card: the most recent militia stint, Present while still enlisted", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history: HISTORY.slice(0, 2), corp_history_12m_count: 2 }),
  );
  const enlisted = corp_card(await render());
  expect(enlisted).toMatch(/class="tag tag--outline[^"]*"[^>]*>Minmatar Militia<\/span>/);
  expect(enlisted).toContain("Present");
  expect(enlisted).not.toContain("until");

  const left = [{ ...HISTORY[1], start_date: "2026-03-01T00:00:00Z", end_date: null }, { ...HISTORY[0], end_date: "2026-03-01T00:00:00Z", start_date: "2025-08-01T00:00:00Z" }];
  get_application_activity.mockResolvedValue(activity({ corp_history: left, corp_history_12m_count: 2 }));
  const former = corp_card(await render());
  expect(former).toMatch(/>Minmatar Militia<\/span>/);
  expect(former).toContain("until Mar 2026");
  expect(former).not.toContain("Present");
});

test("corp history card: history not synced shows the EVE Who link only", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history: [], corp_history_12m_count: 0 }));
  const card = corp_card(await render());

  expect(card).toContain("Corporation &amp; militia history");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("corps in last 12 months");
  expect(card).not.toContain("corp in last 12 months");
  expect(card).not.toContain("tag--outline");
});

test("corp history card: no militia history shows the count and link, no militia line", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history: [HISTORY[1]], corp_history_12m_count: 1 }),
  );
  const card = corp_card(await render());

  expect(card).toContain("1 corp in last 12 months");
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("Militia");
  expect(card).not.toContain("until");
  expect(card).not.toContain("Present");
});

// A FL33T alliance corporation stint (faction_code minmatar_fleet).
function fl33t(start_date: string, end_date: string | null, corporation_id = 98726134) {
  return { corporation_id, corporation_name: "Black Omega Security", start_date, end_date, faction_code: "minmatar_fleet" };
}

const count = (text: string, needle: string) => text.split(needle).length - 1;

test("corp history card: a FL33T stint alone shows one Minmatar Fleet tag for the most recent one", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { ...HISTORY[1], start_date: "2026-06-01T00:00:00Z", end_date: null },
        fl33t("2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z"),
        fl33t("2025-02-01T00:00:00Z", "2025-08-01T00:00:00Z", 98000001),
      ],
      corp_history_12m_count: 3,
    }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/class="tag tag--outline[^"]*"[^>]*>Minmatar Fleet<\/span>/);
  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card).toContain("until Jun 2026");
  expect(card).not.toContain("until Aug 2025");
  expect(card).not.toContain("Militia");
  expect(card).not.toContain("Present");
});

test("corp history card: a FL33T stint still current reads Present", async () => {
  get_application_activity.mockResolvedValue(
    activity({ corp_history: [fl33t("2026-06-01T00:00:00Z", null), HISTORY[1]], corp_history_12m_count: 2 }),
  );
  const card = corp_card(await render());

  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card).toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: militia and FL33T stints show both tags, militia first", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        fl33t("2026-06-01T00:00:00Z", null),
        { ...HISTORY[0], end_date: "2026-06-01T00:00:00Z" },
        HISTORY[1],
        HISTORY[2],
      ],
      corp_history_12m_count: 4,
    }),
  );
  const card = corp_card(await render());

  expect(count(card, ">Amarr Militia</span>")).toBe(1);
  expect(count(card, ">Minmatar Fleet</span>")).toBe(1);
  expect(card).not.toContain("Minmatar Militia");
  expect(card.indexOf(">Amarr Militia</span>")).toBeLessThan(card.indexOf(">Minmatar Fleet</span>"));
  expect(card).toContain("until Aug 2025");
  expect(card).toContain("Present");
  expect(card.indexOf("until Aug 2025")).toBeLessThan(card.indexOf("Present"));
});

test("corp history card: no FL33T stint, no Minmatar Fleet tag", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history: HISTORY, corp_history_12m_count: 3 }));
  const card = corp_card(await render());

  expect(card).toContain("until Aug 2025");
  expect(card).not.toContain("Minmatar Fleet");
});

test("corp history card: no card without a main character", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: [MAIN_SECOND[0]], corp_history: [], corp_history_12m_count: 0 }),
  );
  const html = await render();

  expect(html).not.toContain('id="application-corp-history"');
  expect(html).not.toContain("evewho.com");
});

// Try-to-break-it pass (verify-feature).

test("corp history card: stints sent oldest first still pick the most recent militia stint", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { corporation_id: 1000182, corporation_name: null, start_date: "2024-01-01T00:00:00Z", end_date: "2025-01-01T00:00:00Z", faction_code: "minmatar_militia" },
        { corporation_id: 98999002, corporation_name: null, start_date: "2025-01-01T00:00:00Z", end_date: "2026-02-01T00:00:00Z", faction_code: null },
        { corporation_id: 1000180, corporation_name: null, start_date: "2026-02-01T00:00:00Z", end_date: null, faction_code: "caldari_militia" },
      ],
      corp_history_12m_count: 3,
    }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/>Caldari Militia<\/span>/);
  expect(card).not.toContain("Minmatar Militia");
  expect(card).toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: two Amarr militia stints out of order show the most recent one", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { corporation_id: 1000179, corporation_name: null, start_date: "2023-01-01T00:00:00Z", end_date: "2023-06-01T00:00:00Z", faction_code: "amarr_militia" },
        { corporation_id: 1000182, corporation_name: null, start_date: "2026-01-01T00:00:00Z", end_date: null, faction_code: "minmatar_militia" },
        { corporation_id: 1000179, corporation_name: null, start_date: "2025-02-01T00:00:00Z", end_date: "2025-11-15T00:00:00Z", faction_code: "amarr_militia" },
      ],
      corp_history_12m_count: 3,
    }),
  );
  const card = corp_card(await render());

  expect(count(card, ">Amarr Militia</span>")).toBe(1);
  expect(card).toContain("until Nov 2025");
  expect(card).not.toContain("until Jun 2023");
  expect(card).not.toContain("Minmatar Militia");
});

test("corp history card: null and missing faction codes show no tags", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { corporation_id: 98999002, corporation_name: null, start_date: "2026-01-01T00:00:00Z", end_date: null, faction_code: null },
        { corporation_id: 1000044, corporation_name: null, start_date: "2025-01-01T00:00:00Z", end_date: "2026-01-01T00:00:00Z" },
      ],
      corp_history_12m_count: 2,
    }),
  );
  const card = corp_card(await render());

  expect(card).toContain("2 corps in last 12 months");
  expect(card).not.toContain("tag--outline");
  expect(card).not.toContain("Present");
  expect(card).not.toContain("until");
});

test("corp history card: an unknown *_militia code renders no raw code and no empty tag", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { corporation_id: 1000999, corporation_name: null, start_date: "2026-05-01T00:00:00Z", end_date: null, faction_code: "angel_militia" },
      ],
      corp_history_12m_count: 1,
    }),
  );
  const card = corp_card(await render());

  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("angel_militia");
  expect(card).not.toContain("tag--outline");
  expect(card).not.toContain("Present");
});

test("corp history card: an unknown *_militia code falls back to an older labelled militia stint", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { corporation_id: 1000999, corporation_name: null, start_date: "2026-05-01T00:00:00Z", end_date: null, faction_code: "angel_militia" },
        { corporation_id: 1000180, corporation_name: null, start_date: "2025-01-01T00:00:00Z", end_date: "2026-05-01T00:00:00Z", faction_code: "caldari_militia" },
      ],
      corp_history_12m_count: 2,
    }),
  );
  const card = corp_card(await render());

  expect(card).toMatch(/class="tag tag--outline[^"]*"[^>]*>Caldari Militia<\/span>/);
  expect(card).toContain("until May 2026");
  expect(card).not.toContain("angel_militia");
});

test("corp history card: an end date on the last second of a month reads that month in UTC", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      corp_history: [
        { corporation_id: 98999002, corporation_name: null, start_date: "2026-04-01T00:00:00Z", end_date: null, faction_code: null },
        { corporation_id: 1000182, corporation_name: null, start_date: "2025-06-01T00:00:00Z", end_date: "2026-03-31T23:59:59Z", faction_code: "minmatar_militia" },
      ],
      corp_history_12m_count: 2,
    }),
  );
  const card = corp_card(await render());

  expect(card).toContain("until Mar 2026");
  expect(card).not.toContain("until Apr 2026");
});

test("corp history card: without a main, no card even when history and a count are sent", async () => {
  get_application_activity.mockResolvedValue(
    activity({ characters: [MAIN_SECOND[0]], corp_history: HISTORY, corp_history_12m_count: 3 }),
  );
  const html = await render();

  expect(html).not.toContain('id="application-corp-history"');
  expect(html).not.toContain("corps in last 12 months");
  expect(html).not.toContain("Amarr Militia");
});

test("corp history card: with two characters flagged main, the link is the first main's", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [MAIN_SECOND[0], MAIN_SECOND[1], { ...MAIN_SECOND[1], character_id: 2003, character_name: "Second Main" }],
      corp_history: [],
      corp_history_12m_count: 0,
    }),
  );
  const card = corp_card(await render());

  expect(count(card, 'href="https://evewho.com/character/')).toBe(1);
  expect(card).toContain('href="https://evewho.com/character/2001"');
  expect(card).not.toContain("evewho.com/character/2003");
});

test("corp history card: the EveWho link opens in a new tab and the separator is hidden from screen readers", async () => {
  get_application_activity.mockResolvedValue(activity({ corp_history: HISTORY, corp_history_12m_count: 1 }));
  const card = corp_card(await render());

  expect(card).toContain("1 corp in last 12 months");
  expect(card).toMatch(/<a[^>]*href="https:\/\/evewho\.com\/character\/2001"[^>]*target="_blank"|<a[^>]*target="_blank"[^>]*href="https:\/\/evewho\.com\/character\/2001"/);
  expect(card).toMatch(/aria-hidden="true"[^>]*>·</);

  get_application_activity.mockResolvedValue(activity({ corp_history: [], corp_history_12m_count: 0 }));
  expect(corp_card(await render())).not.toContain("·");
});

test("corp history card: a main's name with quotes is escaped in the aria-label", async () => {
  get_application_activity.mockResolvedValue(
    activity({
      characters: [{ ...MAIN_SECOND[1], character_name: 'Jo "Q" O\'Neil <b>' }],
      corp_history: [],
      corp_history_12m_count: 0,
    }),
  );
  const card = corp_card(await render());

  // The quotes are escaped, so the name can't close the attribute; a "<" inside a quoted attribute is inert.
  expect(card).toContain('aria-label="Jo &#34;Q&#34; O\'Neil <b> — EveWho"');
  expect(card).not.toMatch(/>\s*<b>/);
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
