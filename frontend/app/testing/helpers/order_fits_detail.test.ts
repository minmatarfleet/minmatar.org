/**
 * The order card names a line with Fitting included as "{hull} (fitting
 * included)" (#3557). The order detail sends the line's fitting, so the card's
 * items carry fitting_included from it.
 */
import { expect, test, vi } from "vitest";

vi.mock("@helpers/api.minmatar.org/industry", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/industry")>()),
  get_order_by_id: vi.fn(async () => ({
    id: 7,
    public_short_code: "ABC",
    character_id: 1,
    character_name: "Requester",
    created_at: "2026-12-01T00:00:00Z",
    fulfilled_at: null,
    location: null,
    needed_by: "2026-12-30",
    items: [
      { id: 1, eve_type_id: 644, eve_type_name: "Typhoon", quantity: 2, target_unit_price: "1", estimated_profit_per_unit: null,
        unassigned_quantity: 2, self_assign_window_ends_at: null, assignments: [],
        fitting: { fit_name: "Brawler", eft: "[Typhoon, Brawler]", volume_m3: 10, contents: [] } },
      { id: 2, eve_type_id: 587, eve_type_name: "Rifter", quantity: 1, target_unit_price: "1", estimated_profit_per_unit: null,
        unassigned_quantity: 1, self_assign_window_ends_at: null, assignments: [], fitting: null },
    ],
  })),
}));

import { fetch_order_by_id } from "@helpers/fetching/industry";

test("the order card marks the line whose fitting is included", async () => {
  const order = await fetch_order_by_id(7);
  expect(order.items.map((item) => [item.eve_type_name, item.fitting_included])).toEqual([
    ["Typhoon", true],
    ["Rifter", false],
  ]);
  expect(order.items[0]).not.toHaveProperty("fitting");
});
