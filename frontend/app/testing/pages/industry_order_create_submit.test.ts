// @vitest-environment node
/**
 * Double-clicking "Create order" posted the form twice and made two orders
 * (#3451 IND-3). The form now locks its submit button on the first submit,
 * and the quantity input carries the API's maximum (IND-2).
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/api.minmatar.org/industry", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/industry")>()),
  get_order_capabilities: vi.fn(async () => ({ can_submit: true, produced_only: false })),
  get_order_delivery_locations: vi.fn(async () => [
    { location_id: 1, location_name: "Amamake Staging", short_name: "AMA", staging: true, deployment: false, dock_tickers: [] },
  ]),
  get_products: vi.fn(async () => [
    { id: 1, type_id: 644, name: "Typhoon", strategy: "produced" },
  ]),
}));
vi.mock("@helpers/api.minmatar.org/characters", () => ({
  get_characters_summary: vi.fn(async () => ({
    characters: [{ character_id: 9, character_name: "Builder", is_primary: true, corp_name: "Corp" }],
  })),
}));
vi.mock("@helpers/fetching/campaigns", () => ({
  fetch_campaign_options: vi.fn(async () => []),
}));

import Page from "../../src/pages/industry/orders/create.astro";
import { MAX_ORDER_LINE_QUANTITY } from "@helpers/order_pricing";

test("the create form locks its submit button after the first submit", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(Page, {
    request: new Request("http://localhost/industry/orders/create"),
  });
  expect(html).toContain('x-on:submit="if (submitting) $event.preventDefault(); else submitting = true"');
  expect(html).toContain('x-bind:disabled="lines.length === 0 || submitting"');
  expect(html).toContain(`max="${MAX_ORDER_LINE_QUANTITY}"`);
});
