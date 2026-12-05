// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
//
// fleet_signed_up (#3393) is recorded when the pick-ships save answers with
// the fleet-ships-picked HX-Trigger header and the picker form listens for it.
// The browser half is the e2e spec "member picks a ship for the live fleet and
// fleet_signed_up is recorded" (it needs the SDE, which CI lacks); this covers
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
  fetch_fleet_by_id: () => Promise.reject(new Error("not under test")),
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
  });
});

test("an off-doctrine hull counts as a ship", async () => {
  set_my_ship_volunteers.mockResolvedValue([]);
  const response = await save({ ship_123458: "s:587" });

  expect(JSON.parse(response.headers.get("HX-Trigger") ?? "null")).toEqual({
    "fleet-ships-picked": { fleet_id: 123, ships: 1 },
  });
});

test("clearing every pick sends no trigger", async () => {
  set_my_ship_volunteers.mockResolvedValue([]);
  const response = await save({ ship_123458: "" });

  expect(response.headers.get("HX-Trigger")).toBeNull();
});

test("a failed save sends no trigger", async () => {
  set_my_ship_volunteers.mockRejectedValue(new Error("Fleet is closed"));
  const response = await save({ ship_123458: "f:7" });

  expect(response.headers.get("HX-Trigger")).toBeNull();
});

test("the picker form records fleet_signed_up from the trigger's detail", async () => {
  const { readFile } = await import("node:fs/promises");
  const source = await readFile(new globalThis.URL("../../src/pages/partials/fleet_pick_ships_modal_component.astro", import.meta.url), "utf8");

  expect(source).toContain("hx-on:fleet-ships-picked={SIGNED_UP}");
  expect(source).toMatch(/capture_event\('fleet_signed_up', \{ fleet_id: event\.detail\.fleet_id, ships: event\.detail\.ships \}\)/);
});
