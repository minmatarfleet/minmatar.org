// Owner decision 2026-12-07 (FLT-18): only alliance and associate members
// create fitting buy orders. Everyone else sees no Create order button, and
// the new order page refuses them.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

const allowed = { value: false };

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: "features", led_corporations: [] }),
  can: (_gates: unknown, gate: string) => gate === "market.fitting_buy_orders.create" && allowed.value,
}));
vi.mock("@helpers/api.minmatar.org/fitting_buy_orders", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fitting_buy_orders")>()),
  list_fitting_buy_orders: vi.fn(async () => []),
}));
vi.mock("@helpers/api.minmatar.org/ships", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/ships")>()),
  get_fittings: vi.fn(async () => []),
}));

import IndexPage from "../../src/pages/market/fitting_orders/index.astro";
import NewPage from "../../src/pages/market/fitting_orders/new.astro";

const render = async (page: any, path: string) => {
  const container = await AstroContainer.create();
  return container.renderToResponse(page, {
    request: new Request(`http://localhost${path}`),
  });
};

beforeEach(() => {
  allowed.value = false;
});

test("a pilot outside the alliance sees no Create order button", async () => {
  const html = await (await render(IndexPage, "/market/fitting_orders/")).text();
  expect(html).not.toContain('href="/market/fitting_orders/new/"');
});

test("an alliance or associate member sees the Create order button", async () => {
  allowed.value = true;
  const html = await (await render(IndexPage, "/market/fitting_orders/")).text();
  expect(html).toContain('href="/market/fitting_orders/new/"');
});

test("the new order page refuses a pilot outside the alliance", async () => {
  const response = await render(NewPage, "/market/fitting_orders/new/");
  expect(response.status).toBe(403);
});
