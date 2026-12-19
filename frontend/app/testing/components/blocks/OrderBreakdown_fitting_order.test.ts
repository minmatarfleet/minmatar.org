// #3557 review: on the order breakdown, only a pilot who has claimed ships on a
// fitted line gets "Review a Jita fitting order", and only for their own ships.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: "features", led_corporations: [] }),
  can: (_ctx: unknown, key: string) => key === "market.fitting_buy_orders.create",
}));

import OrderBreakdown from "@components/blocks/OrderBreakdown.astro";

const fitted_line = (assignments: unknown[]) => ({
  id: 141,
  eve_type_id: 587,
  eve_type_name: "Rifter",
  quantity: 20,
  unassigned_quantity: 20,
  self_assign_maximum: null,
  self_assign_window_ends_at: new Date("2026-08-31T15:15:35.283Z"),
  target_unit_price: null,
  estimated_profit_per_unit: null,
  assignments,
  fitting: {
    fit_name: "Rifter - Fleet Tackle",
    eft: "[Rifter, Rifter - Fleet Tackle]\nWarp Disruptor II\n",
    volume_m3: 12.5,
    contents: [{ eve_type_id: 3831, eve_type_name: "Warp Disruptor II", quantity: 1, group: "module" }],
  },
});

const claim = (character_id: number, quantity: number) => ({
  id: 286,
  character_id,
  character_name: "Pilot",
  quantity,
  target_unit_price: null,
  delivered_quantity: 0,
  delivered_at: null,
  has_blueprints: false,
});

const render = async (assignments: unknown[]) => {
  const container = await AstroContainer.create();
  return container.renderToString(OrderBreakdown, {
    props: { order_id: 46, primary_character_id: 95434311, location_name: undefined, order_breakdown: [fitted_line(assignments)] },
  });
};

test("a pilot with no claim on the line gets no Jita fitting order", async () => {
  const html = await render([claim(123, 5)]);

  expect(html).toContain("Fitting: 250 m³ for 20 ships (hull not counted)");
  expect(html).not.toContain("Review a Jita fitting order");
  expect(html).not.toContain('name="prefill"');
});

test("a pilot who claimed ships gets the Jita fitting order for their own ships", async () => {
  const html = await render([claim(95434311, 4)]);

  expect(html).toContain("Review a Jita fitting order");
  expect(html).toContain('name="custom_quantity" value="4"');
  expect(html).not.toContain('name="custom_quantity" value="20"');
});
