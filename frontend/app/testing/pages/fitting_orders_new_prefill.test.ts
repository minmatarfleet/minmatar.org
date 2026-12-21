// #3557: "Review a Jita fitting order" on an industry order line fills in the
// new fitting order page for the pilot to review; only Create order places it,
// and that button locks after the first press.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

const create = vi.hoisted(() => vi.fn(async () => ({ id: 42 })));

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: "features", led_corporations: [] }),
  can: (_gates: unknown, gate: string) => gate === "market.fitting_buy_orders.create",
}));
vi.mock("@helpers/api.minmatar.org/fitting_buy_orders", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/fitting_buy_orders")>()),
  create_fitting_buy_order: create,
}));
vi.mock("@helpers/api.minmatar.org/ships", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/ships")>()),
  get_fittings: vi.fn(async () => []),
}));

import NewPage from "../../src/pages/market/fitting_orders/new.astro";

const EFT = "[Rifter, Rifter - Fleet Tackle]\nWarp Disruptor II\n";

const post = async (fields: Record<string, string>) => {
  const container = await AstroContainer.create();
  const body = new URLSearchParams(fields);
  return container.renderToResponse(NewPage, {
    request: new Request("http://localhost/market/fitting_orders/new/", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body,
    }),
  });
};

beforeEach(() => {
  create.mockClear();
});

test("a prefill post fills in the fit and the number of ships and places no order", async () => {
  const response = await post({ prefill: "1", custom_eft: EFT, custom_quantity: "4" });
  const html = await response.text();

  expect(response.status).toBe(200);
  expect(create).not.toHaveBeenCalled();
  expect(html).toContain("[Rifter, Rifter - Fleet Tackle]");
  expect(html).toMatch(/name="custom_quantity"[^>]*value="4"|value="4"[^>]*name="custom_quantity"/);
});

test("Create order still places the order", async () => {
  const response = await post({ lines_json: "[]", custom_eft: EFT, custom_quantity: "4" });

  expect(create).toHaveBeenCalledTimes(1);
  expect(create).toHaveBeenCalledWith("token", { lines: [], custom_fits: [{ eft: EFT, quantity: 4 }] });
  expect(response.status).toBe(302);
});

test("Create order locks after the first press, so a double click places one order", async () => {
  const html = await (await post({ prefill: "1", custom_eft: EFT, custom_quantity: "1" })).text();

  expect(html).toContain("if (submitting) $event.preventDefault(); else submitting = true");
  expect(html).toMatch(/x-bind:disabled="\(cart\.length === 0 (&amp;|&#38;){2} !custom_eft\.trim\(\)\) \|\| submitting"/);
});
