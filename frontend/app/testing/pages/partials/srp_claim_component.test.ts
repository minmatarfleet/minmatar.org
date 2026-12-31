// The SRP claim dialog, step by step (#3788).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { every_answer, guardian_killmail, one_module_different, three_losses } from "../../../rust/fixtures/features/srp_claims";

const viewer = vi.hoisted(() => ({ allowed: true, onboarded: true }));
const api = vi.hoisted(() => ({
  resolve_killmail: vi.fn(), create_fleet_srp: vi.fn(), get_fleet_my_srp: vi.fn(), fetch_combatlog_analysis: vi.fn(),
}));
vi.mock("@helpers/request_user", () => ({ get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }) }));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
  can: (_: unknown, gate: string) => gate === "srp.resolve" && viewer.allowed,
}));
vi.mock("@helpers/onboarding/srpRedirect", () => ({ should_redirect_to_srp_onboarding: async () => !viewer.onboarded }));
vi.mock("@helpers/api.minmatar.org/srp", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/srp")>()),
  resolve_killmail: api.resolve_killmail,
  create_fleet_srp: api.create_fleet_srp,
}));
vi.mock("@helpers/api.minmatar.org/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fleets")>()),
  get_fleet_my_srp: api.get_fleet_my_srp,
}));
vi.mock("@helpers/fetching/combatlog", () => ({ fetch_combatlog_analysis: api.fetch_combatlog_analysis }));
vi.mock("@helpers/fetching/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/fetching/fleets")>()),
  fetch_fleet_by_id: vi.fn(async () => ({
    id: 3788, tracking: { start_time: "2026-12-20T19:00:00Z", end_time: "2026-12-20T21:10:00Z" },
  })),
}));

import Partial from "../../../src/pages/partials/srp_claim_component.astro";

const URL_BASE = "http://localhost/partials/srp_claim_component/";
const LINK = "https://zkillboard.com/kill/131000001/";

const render = async (request: Request) => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Partial, { request });
  return { response, html: await response.text() };
};
const open = (query = "") => render(new Request(`${URL_BASE}${query}`));
const submit = (fields: Record<string, string>) =>
  render(new Request(URL_BASE, { method: "POST", body: new URLSearchParams({ fleet_id: "3788", external_killmail_link: LINK, ...fields }) }));

beforeEach(() => {
  viewer.allowed = true;
  viewer.onboarded = true;
  Object.values(api).forEach((mock) => mock.mockReset());
  api.resolve_killmail.mockResolvedValue(guardian_killmail);
});

it("is refused without the gate", async () => {
  viewer.allowed = false;
  expect((await open("?fleet_id=3788")).response.status).toBe(403);
});

it("sends a pilot who hasn't read the SRP rules to them", async () => {
  viewer.onboarded = false;
  const { response, html } = await open("?fleet_id=3788");
  expect(`${html}${[...response.headers].join()}`).toContain("/ships/srp/onboarding/");
  expect(api.get_fleet_my_srp).not.toHaveBeenCalled();
});

describe("picking the loss", () => {
  it("offers only the ones that can still be claimed", async () => {
    api.get_fleet_my_srp.mockResolvedValue([...three_losses.slice(1), ...every_answer.slice(0, 5)]);
    const { html } = await open("?fleet_id=3788");
    expect(html).toContain("Which ship?");
    expect(html).toContain("Lost during this fleet, 19:00 to 21:10");
    expect(html.match(/killmail_id=/g)).toHaveLength(2);
    expect(html).not.toContain("Devoter");
  });

  it("asks for a link when the fleet has none left", async () => {
    api.get_fleet_my_srp.mockResolvedValue([]);
    expect((await open("?fleet_id=3788")).html).toContain("Killmail link");
  });
});

describe("a pasted link", () => {
  it("lists the fleets of that time, the ones they were in first", async () => {
    const fleet = { id: 1, objective: "Home defence", start_time: "2026-12-20T19:00:00Z", in_fleet: false, fleet_commander: { character_name: "An FC" } };
    api.resolve_killmail.mockResolvedValue({ ...guardian_killmail, fleet_check: null, candidate_fleets: [fleet, { ...fleet, id: 2, objective: "Defend the ihub", in_fleet: true }] });
    const { html } = await open(`?external_killmail_link=${encodeURIComponent(LINK)}`);
    expect(html).toContain("Which fleet?");
    expect(html.indexOf("Defend the ihub")).toBeLessThan(html.indexOf("Home defence"));
  });

  it("says SRP pays for fleet losses when no fleet was running", async () => {
    const { html } = await open(`?external_killmail_link=${encodeURIComponent(LINK)}`);
    expect(html).toContain("No fleet was running when your Guardian died.");
  });

  it("keeps a bad link in the field and says what is wrong", async () => {
    api.resolve_killmail.mockRejectedValue(new Error("Killmail link not valid"));
    const { html } = await open("?external_killmail_link=nonsense");
    expect(html).toContain('value="nonsense"');
    expect(html).toContain("Killmail link not valid");
    expect(html).toContain('aria-invalid="true"');
  });
});

describe("the form", () => {
  it("shows how the fit differs and what it pays", async () => {
    api.resolve_killmail.mockResolvedValue({ ...guardian_killmail, fleet_check: { in_fleet: true, problem: null, fit_check: one_module_different } });
    const { html } = await open("?fleet_id=3788&killmail_id=131000001");
    expect(api.resolve_killmail).toHaveBeenCalledWith("token", LINK, 3788);
    for (const text of ["In the fleet when it died", "One module is different", "Your fit", "Damage Control II", "Submit for 300M\u00a0ISK"])
      expect(html).toContain(text);
  });

  it("says why there is nothing to submit instead", async () => {
    api.resolve_killmail.mockResolvedValue({ ...guardian_killmail, expired: true });
    const { html } = await open("?fleet_id=3788&killmail_id=131000001");
    expect(html).toContain("Not submitted in time.");
    expect(html).not.toContain("<form");
  });

  it("offers to try again when a loss from our own list can't be read", async () => {
    api.resolve_killmail.mockRejectedValue(new Error("EVE's killmail service didn't answer."));
    const { html } = await open("?fleet_id=3788&killmail_id=131000001");
    expect(html).toContain("srp_claim_component");
    expect(html).not.toContain("Killmail link");
  });
});

describe("submitting", () => {
  it("saves the claim, tells the page and says how to help pay for SRP", async () => {
    api.fetch_combatlog_analysis.mockResolvedValue({ id: 9 });
    const { response, html } = await submit({ comments: " Primary. ", gziped_combatlog: btoa("log") });
    expect(api.create_fleet_srp).toHaveBeenCalledWith("token", { fleet_id: 3788, external_killmail_link: LINK, comments: "Primary.", combat_log_id: 9 });
    expect(response.headers.get("HX-Trigger")).toBe("srp-claimed");
    expect(html).toContain("Killmail submitted");
    expect(html).toContain("MINMATAR");
  });

  it("needs what happened, and leaves the form as it is", async () => {
    const { response, html } = await submit({ comments: "   " });
    expect(api.create_fleet_srp).not.toHaveBeenCalled();
    expect(response.headers.get("HX-Retarget")).toBe("#srp-claim-error");
    expect(response.headers.get("HX-Trigger")).toBeNull();
    expect(html.trim()).toBe("Say what happened.");
  });

  it("shows why the API refused, without losing what they wrote", async () => {
    api.create_fleet_srp.mockRejectedValue(new Error("This loss is more than 7 days old"));
    const { response, html } = await submit({ comments: "Primary." });
    expect(response.headers.get("HX-Retarget")).toBe("#srp-claim-error");
    expect(html.trim()).toBe("This loss is more than 7 days old");
  });

  it("still says it is submitted when the summary can't be read afterwards", async () => {
    api.resolve_killmail.mockRejectedValue(new Error("down"));
    const { response, html } = await submit({ comments: "Primary." });
    expect(response.headers.get("HX-Trigger")).toBe("srp-claimed");
    expect(response.headers.get("HX-Retarget")).toBeNull();
    expect(html).toContain("Killmail submitted");
  });
});
