// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// fleet_signed_up (#3393) is recorded when the pick-ships save answers with
// the fleet-ships-picked HX-Trigger header and the picker form listens for it.
// The browser half is the e2e spec "a pilot signs up in one press, changes ship
// and takes it back" (it needs the SDE, which CI lacks); this covers
// the server half in CI.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const set_my_ship_volunteers = vi.fn();
vi.mock("@helpers/api.minmatar.org/fleets", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fleets")>()),
  set_my_ship_volunteers: (...args: unknown[]) => set_my_ship_volunteers(...args),
}));
// The re-render after the save isn't under test: fail it fast.
vi.mock("@helpers/fetching/fleets", () => ({
  // Over, so the page's pieces aren't drawn: only the events are under test.
  fetch_fleet_by_id: () => Promise.resolve({ tracking: { end_time: "2027-01-01T20:00:00Z" } }),
}));
vi.mock("@helpers/sde/ships", async (original) => ({
  ...(await original<typeof import("@helpers/sde/ships")>()),
  get_ship_hulls: () => Promise.resolve([{ type_id: 587, name: "Rifter" }]),
}));

import FleetShipVolunteers from "@/pages/partials/fleet_ship_volunteers_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 2, username: "pilot" }).encode();
const URL = "http://localhost:4321/partials/fleet_ship_volunteers_component/?fleet_id=123&action=pick_ships";

async function save(fields: Record<string, string>) {
  const body = new URLSearchParams(fields);
  const container = await AstroContainer.create();
  return container.renderToResponse(FleetShipVolunteers, {
    request: new Request(URL, {
      method: "POST",
      body,
      headers: { cookie: `auth_token=${AUTH_TOKEN}`, "content-type": "application/x-www-form-urlencoded" },
    }),
  });
}

beforeEach(() => {
  set_my_ship_volunteers.mockReset();
});

test("a save with a ship sends fleet-ships-picked with the fleet and ship count", async () => {
  set_my_ship_volunteers.mockResolvedValue([]);
  const response = await save({ ship_123458: "f:7", ship_123459: "" });

  expect(set_my_ship_volunteers).toHaveBeenCalledWith(AUTH_TOKEN, 123, [
    { character_id: 123458, fitting_id: 7, fleet_fitting_id: null },
    { character_id: 123459, fitting_id: null, fleet_fitting_id: null },
  ]);
  expect(JSON.parse(response.headers.get("HX-Trigger") ?? "null")).toEqual({
    "fleet-ships-picked": { fleet_id: 123, ships: 1 },
    "fleet-ships-saved": {},
  });
});

test("an off-doctrine hull counts as a ship", async () => {
  set_my_ship_volunteers.mockResolvedValue([]);
  const response = await save({ ship_123458: "s:587" });

  expect(JSON.parse(response.headers.get("HX-Trigger") ?? "null")).toEqual({
    "fleet-ships-picked": { fleet_id: 123, ships: 1 },
    "fleet-ships-saved": {},
  });
});

test("clearing every pick is saved, and is no sign-up", async () => {
  set_my_ship_volunteers.mockResolvedValue([]);
  const response = await save({ ship_123458: "" });

  expect(JSON.parse(response.headers.get("HX-Trigger") ?? "null")).toEqual({ "fleet-ships-saved": {} });
});

test("a failed save only says so, with Try again", async () => {
  set_my_ship_volunteers.mockRejectedValue(new Error("Fleet is closed"));
  const response = await save({ ship_123458: "f:7" });

  expect(JSON.parse(response.headers.get("HX-Trigger") ?? "null")).toEqual({
    "toast:show": { text: "Your ships weren't saved", tone: "failed", action: { label: "Try again", repeat: true } },
  });
});

test("every form that picks ships records fleet_signed_up from the trigger's detail", async () => {
  const { readFile } = await import("node:fs/promises");
  const { SIGNED_UP } = await import("@helpers/fleet_coming");
  for (const file of [
    "pages/partials/fleet_pick_ships_modal_component",
    "components/blocks/FleetComingAction",
    "components/blocks/FleetShipDialog",
    "components/blocks/FleetFlying",
    "components/blocks/FleetFlyingGrid",
  ]) {
    const source = await readFile(new globalThis.URL(`../../src/${file}.astro`, import.meta.url), "utf8");
    expect(source, file).toContain("{...SIGNED_UP}");
  }
  expect(SIGNED_UP["hx-on:fleet-ships-picked"]).toMatch(
    /capture_event\('fleet_signed_up', \{ fleet_id: event\.detail\.fleet_id, ships: event\.detail\.ships \}\)/,
  );
});
