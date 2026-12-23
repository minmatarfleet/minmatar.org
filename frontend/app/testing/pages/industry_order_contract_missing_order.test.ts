// @vitest-environment node
/**
 * /industry/orders/contract/ and /industry/orders/invoice/ opened without an
 * order (from history or a crawler) asked the API for order 0 and showed
 * "Order 0 not found" (#3411). With no order to show they send the pilot to
 * their orders instead.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/api.minmatar.org/industry", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/industry")>()),
  get_order_by_id: vi.fn(async (id: number) => {
    throw new Error(`Order ${id} not found`);
  }),
}));

import Contract from "../../src/pages/industry/orders/contract.astro";
import Invoice from "../../src/pages/industry/orders/invoice.astro";
import { get_order_by_id } from "@helpers/api.minmatar.org/industry";

const get_order = vi.mocked(get_order_by_id);

async function render(Page: any, path: string) {
  const container = await AstroContainer.create();
  return container.renderToResponse(Page, {
    request: new Request(`http://localhost:4321${path}`),
  });
}

beforeEach(() => {
  get_order.mockClear();
});

test("the contract page without an order_id redirects to the orders page", async () => {
  const response = await render(Contract, "/industry/orders/contract/");
  expect(response.status).toBe(302);
  expect(response.headers.get("location")).toBe("/industry/orders/");
  expect(get_order).not.toHaveBeenCalled();
});

test("the contract page with order_id 0 redirects to the orders page", async () => {
  const response = await render(Contract, "/industry/orders/contract/?order_id=0&item_id=1&assignment_id=1");
  expect(response.status).toBe(302);
  expect(response.headers.get("location")).toBe("/industry/orders/");
  expect(get_order).not.toHaveBeenCalled();
});

test("the contract page with a non-numeric order_id redirects to the orders page", async () => {
  const response = await render(Contract, "/industry/orders/contract/?order_id=abc");
  expect(response.status).toBe(302);
  expect(response.headers.get("location")).toBe("/industry/orders/");
  expect(get_order).not.toHaveBeenCalled();
});

test("the contract page with an order_id still loads the order", async () => {
  const response = await render(Contract, "/industry/orders/contract/?order_id=42&item_id=1&assignment_id=1");
  expect(response.status).toBe(200);
  expect(get_order).toHaveBeenCalledWith("token", 42);
});

test("the invoice page without an order_id redirects to the orders page", async () => {
  const response = await render(Invoice, "/industry/orders/invoice/");
  expect(response.status).toBe(302);
  expect(response.headers.get("location")).toBe("/industry/orders/");
  expect(get_order).not.toHaveBeenCalled();
});
