// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// The fleet page's sign-up (#3787): what each press sends to the API, and the
// pieces of the page its answer swaps in.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const api = vi.hoisted(() => ({
  say_coming: vi.fn(),
  cant_make_it: vi.fn(),
  put_fleet_targets: vi.fn(),
  update_fleet: vi.fn(),
  get_fleet_composition: vi.fn(),
  get_fleet_targets: vi.fn(),
  get_fleet_coming: vi.fn(),
  get_fleet_ship_volunteers: vi.fn(),
  get_fleet_roles: vi.fn(),
  get_my_target_hangar: vi.fn(),
}));
const fetch_fleet_by_id = vi.hoisted(() => vi.fn());
vi.mock("@helpers/api.minmatar.org/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fleets")>()),
  ...api,
}));
vi.mock("@helpers/fetching/fleets", () => ({ fetch_fleet_by_id }));
vi.mock("@helpers/fetching/characters", () => ({ get_characters_summary_sorted: () => Promise.resolve({ characters: [] }) }));

import FleetShipVolunteers from "@/pages/partials/fleet_ship_volunteers_component.astro";
import { coming_with_one, coming_before_ships, fleet_ships_view } from "../../rust/fixtures/features/fleets";
import type { FleetShipsView } from "@helpers/fleet_coming";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 2, username: "pilot" }).encode();

const serve = (view: FleetShipsView) => {
  fetch_fleet_by_id.mockResolvedValue(view.fleet);
  api.get_fleet_composition.mockResolvedValue(view.composition);
  api.get_fleet_targets.mockResolvedValue(view.targets);
  api.get_fleet_coming.mockResolvedValue(view.coming);
  api.get_fleet_ship_volunteers.mockResolvedValue(view.volunteers);
  api.get_fleet_roles.mockResolvedValue(null);
  api.get_my_target_hangar.mockResolvedValue(view.hangar);
};

async function press(query: string, fields: Record<string, string> = {}) {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(FleetShipVolunteers, {
    request: new Request(`http://localhost:4321/partials/fleet_ship_volunteers_component/?fleet_id=9401&${query}`, {
      method: "POST",
      body: new URLSearchParams(fields),
      headers: { cookie: `auth_token=${AUTH_TOKEN}`, "content-type": "application/x-www-form-urlencoded" },
    }),
  });
  return { status: response.status, events: JSON.parse(response.headers.get("HX-Trigger") ?? "null"), html: (await response.text()).replaceAll("&#39;", "'") };
}

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  serve(fleet_ships_view);
});

test("I'm coming signs up and swaps in every piece that shows it", async () => {
  api.say_coming.mockResolvedValue(coming_with_one.coming);
  serve(coming_with_one);
  const { events, html } = await press("action=coming");

  expect(api.say_coming).toHaveBeenCalledWith(AUTH_TOKEN, 9401);
  expect(events).toEqual({ "fleet-ships-picked": { fleet_id: 9401, ships: 1 }, "fleet-ships-saved": {} });
  for (const id of ["fleet-coming-action", "fleet-coming", "fleet-bring", "fleet-who"])
    expect(html).toMatch(new RegExp(`id="${id}"[^>]*hx-swap-oob="true"`));
  expect(html).toContain("You're coming");
});

test("before there are ships the answer counts but is no ship sign-up", async () => {
  api.say_coming.mockResolvedValue(coming_before_ships.coming);
  serve(coming_before_ships);
  const { events, html } = await press("action=coming");

  expect(events).toEqual({ "fleet-ships-saved": {} });
  expect(html).toContain("hasn't picked ships yet");
});

test("I can't make it takes the pilot off", async () => {
  api.cant_make_it.mockResolvedValue(fleet_ships_view.coming);
  await press("action=cant_make_it");

  expect(api.cant_make_it).toHaveBeenCalledWith(AUTH_TOKEN, 9401);
  expect(api.say_coming).not.toHaveBeenCalled();
});

test("a refused sign-up says why and sends no other event", async () => {
  api.say_coming.mockRejectedValue(Object.assign(new Error("This fleet is over"), { cause: 409 }));
  const { events } = await press("action=coming");

  expect(events).toEqual({ "toast:show": { text: "You weren't added. This fleet is over", tone: "failed" } });
});

test("an invited pilot who comes is told they're in, as the invite goes away", async () => {
  api.say_coming.mockResolvedValue(coming_with_one.coming);
  serve({ ...coming_with_one, fleet: { ...coming_with_one.fleet, my_invite_answer: "in" } });
  const { events } = await press("action=coming");

  expect(events["toast:show"]).toEqual({ text: "You're in" });
});

test("a pilot can't set what to bring", async () => {
  const { status } = await press("action=bring", { ship_24702: "10" });

  expect(status).toBe(403);
  expect(api.put_fleet_targets).not.toHaveBeenCalled();
});

test("the FC's counts are saved; a ship at 0 is not asked for", async () => {
  api.put_fleet_targets.mockResolvedValue([]);
  const { events } = await press("action=bring&can_manage=true", { doctrine_id: "12", ship_24702: "10", ship_11978: "0" });

  expect(api.update_fleet).not.toHaveBeenCalled();
  expect(api.put_fleet_targets).toHaveBeenCalledWith(AUTH_TOKEN, 9401, [
    { name: "Hurricane", target: 10, ship_type_ids: [24702], group_ids: [] },
  ]);
  expect(events).toEqual({ "fleet-ships-saved": {} });
});

test("another doctrine is saved before its counts, and Add a ship opens the picker", async () => {
  api.update_fleet.mockResolvedValue(true);
  api.put_fleet_targets.mockResolvedValue([]);
  const { events } = await press("action=bring&can_manage=true", { doctrine_id: "13", ship_24702: "5", then: "add" });

  expect(api.update_fleet).toHaveBeenCalledWith(AUTH_TOKEN, { doctrine_id: 13 }, 9401);
  expect(api.update_fleet.mock.invocationCallOrder[0]).toBeLessThan(api.put_fleet_targets.mock.invocationCallOrder[0]);
  expect(events).toEqual({ "fleet-ships-add": {} });
});
