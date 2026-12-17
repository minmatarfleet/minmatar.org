import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

const gate = vi.hoisted(() => ({ allowed: true }));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: "features", led_corporations: [] }),
  can: (_ctx: unknown, key: string) => key === "market.fitting_buy_orders.create" && gate.allowed,
}));

import OrderFitting from "@components/blocks/OrderFitting.astro";

const EFT = "[Rifter, Rifter - Fleet Tackle]\nWarp Disruptor II\n\nHammerhead II x2\n";

const render = async (props: Record<string, unknown> = {}) => {
  const container = await AstroContainer.create();
  return container.renderToString(OrderFitting, {
    props: {
      id: "fit-1",
      hull_name: "Rifter",
      fitting: {
        fit_name: "Rifter - Fleet Tackle",
        eft: EFT,
        volume_m3: 12.5,
        contents: [
          { eve_type_id: 3831, eve_type_name: "Warp Disruptor II", quantity: 1, group: "module" },
          { eve_type_id: 2185, eve_type_name: "Hammerhead II", quantity: 2, group: "drone" },
        ],
      },
      hulls: 3,
      ...props,
    },
  });
};

beforeEach(() => {
  gate.allowed = true;
});

test("Buy fitting in Jita posts the EFT and the number of ships to a new fitting order", async () => {
  const html = await render();

  expect(html).toContain('action="/market/fitting_orders/new/"');
  expect(html).toContain('name="custom_quantity" value="3"');
  expect(html).toContain('name="lines_json" value="[]"');
  expect(html).toMatch(/name="custom_eft" value="\[Rifter, Rifter - Fleet Tackle\]/);
  expect(html).toContain("Buy fitting in Jita");
});

test("the copy button holds the whole EFT", async () => {
  const html = await render();

  expect(html).toContain("copyFitToClipboard('fit-1')");
  expect(html).toContain('id="fit-1"');
  expect(html).toContain("Hammerhead II x2");
});

test("the m3 is for the ships asked for, the hull not counted", async () => {
  const html = await render();

  expect(html).toContain("Fitting: 37.5 m³ for 3 ships (hull not counted)");
});

test("no Jita fitting order without access to fitting orders", async () => {
  gate.allowed = false;
  const html = await render();

  expect(html).not.toContain("Buy fitting in Jita");
  expect(html).toContain("Copy EFT");
});

test("no Jita fitting order inside another form", async () => {
  const html = await render({ jita_order: false });

  expect(html).not.toContain("/market/fitting_orders/new/");
});
