/**
 * The orders list groups by delivery location. The API leaves out a location
 * the viewer may not see, and those orders stay on the list in one group.
 */
import { beforeEach, expect, test, vi } from "vitest";

const { get_orders } = vi.hoisted(() => ({ get_orders: vi.fn() }));

vi.mock("@helpers/api.minmatar.org/industry", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/industry")>()),
  get_orders_with_location: get_orders,
}));

import { fetch_orders_by_locations } from "@helpers/fetching/industry";

const order = (id: number, location_name: string | null, fulfilled_at: string | null = null) => ({
  id,
  public_short_code: `O${id}`,
  character_id: 1,
  character_name: "Requester",
  created_at: "2026-12-01T00:00:00Z",
  needed_by: "2026-12-30",
  fulfilled_at,
  location: location_name ? { location_id: 60000 + id, location_name } : null,
  items: [],
  assigned_to: [],
});

beforeEach(() => {
  get_orders.mockReset();
});

test("orders without a location to show share one labelled group", async () => {
  get_orders.mockResolvedValue([order(1, "Amamake"), order(2, null), order(3, null)]);
  const groups = await fetch_orders_by_locations("token", "Undisclosed location");
  expect(get_orders).toHaveBeenCalledWith("token");
  expect(
    Object.fromEntries(groups.map((group) => [group.location_name, group.orders.map((row) => row.id)])),
  ).toEqual({ Amamake: [1], "Undisclosed location": [2, 3] });
});

test("history lists fulfilled orders only, and nobody signed in still gets the list", async () => {
  get_orders.mockResolvedValue([order(1, "Amamake"), order(2, null, "2026-12-02T00:00:00Z")]);
  const groups = await fetch_orders_by_locations(false, "Undisclosed location", true);
  expect(groups.map((group) => group.orders.map((row) => row.id))).toEqual([[2]]);
  get_orders.mockResolvedValue([]);
  expect(await fetch_orders_by_locations(false, "Undisclosed location")).toEqual([]);
});
