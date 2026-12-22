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
  create_order: vi.fn(async () => ({ order_id: 42, public_short_code: "ABC" })),
  get_order_delivery_locations: vi.fn(async () => [
    { location_id: 1, location_name: "Amamake Staging", short_name: "AMA", staging: true, deployment: false, dock_tickers: [] },
  ]),
  get_products: vi.fn(async () => [
    { id: 1, type_id: 644, name: "Typhoon", strategy: "produced" },
    { id: 2, type_id: 519, name: "Gyrostabilizer II", strategy: "produced" },
  ]),
}));
vi.mock("@helpers/sde/ships", async (original) => ({
  ...(await original<typeof import("@helpers/sde/ships")>()),
  ship_type_ids: vi.fn(async () => new Set([644])),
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
import { create_order } from "@helpers/api.minmatar.org/industry";
import { ship_type_ids } from "@helpers/sde/ships";

const render_create = async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(Page, {
    request: new Request("http://localhost/industry/orders/create"),
  });
  return html.replaceAll("&quot;", '"');
};

test("the create form locks its submit button after the first submit", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(Page, {
    request: new Request("http://localhost/industry/orders/create"),
  });
  expect(html).toContain('x-on:submit="if (submitting) $event.preventDefault(); else submitting = true"');
  expect(html).toContain('x-bind:disabled="lines.length === 0 || submitting"');
  expect(html).toContain(`max="${MAX_ORDER_LINE_QUANTITY}"`);
});

test("Create order sends an idempotency key so a repeated submit makes one order", async () => {
  const needed_by = new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10);
  const form = () => new URLSearchParams({
    needed_by,
    location_id: "1",
    character_id: "9",
    contract_to: "Builder",
    items_json: JSON.stringify([{ eve_type_id: 644, quantity: 2 }]),
  });
  const submit = async () => {
    const container = await AstroContainer.create();
    return container.renderToResponse(Page, {
      request: new Request("http://localhost/industry/orders/create", {
        method: "POST",
        body: form(),
        headers: { "content-type": "application/x-www-form-urlencoded" },
      }),
    });
  };
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-07T12:00:05Z") });
  try {
    const first = await submit();
    vi.setSystemTime(new Date("2026-12-07T12:00:40Z"));
    await submit();
    expect(first.status).toBe(302);
  } finally {
    vi.useRealTimers();
  }
  const calls = vi.mocked(create_order).mock.calls;
  expect(calls).toHaveLength(2);
  expect(calls[0][1].idempotency_key).toMatch(/^[0-9a-f]{64}$/);
  expect(calls[1][1].idempotency_key).toBe(calls[0][1].idempotency_key);
});

test("each order line has a Fitting included box with a place to paste the fit", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(Page, {
    request: new Request("http://localhost/industry/orders/create"),
  });
  expect(html).toContain("data-fitting-included");
  expect(html).toContain('x-model="line.fitting_included"');
  expect(html).toContain('x-model="line.fit_eft"');
  expect(html).toContain("data-fit-eft");
  // The fit has its own field, which the totals partial's GET leaves out of its URL.
  expect(html).toContain('name="fits_json" x-bind:value="fits_json()"');
  expect(html).toContain('hx-params="not fits_json"');
});

test("Fitting included sends the fit with the hull line, and a blank fit is left out", async () => {
  const needed_by = new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10);
  const eft = "[Typhoon, Brawler]\nLarge Shield Extender II";
  const container = await AstroContainer.create();
  vi.mocked(create_order).mockClear();
  await container.renderToResponse(Page, {
    request: new Request("http://localhost/industry/orders/create", {
      method: "POST",
      body: new URLSearchParams({
        needed_by,
        location_id: "1",
        character_id: "9",
        contract_to: "Builder",
        items_json: JSON.stringify([
          { eve_type_id: 644, quantity: 3 },
          { eve_type_id: 645, quantity: 1 },
        ]),
        fits_json: JSON.stringify({ 644: eft, 645: "   " }),
      }),
      headers: { "content-type": "application/x-www-form-urlencoded" },
    }),
  });
  const items = vi.mocked(create_order).mock.calls[0][1].items;
  expect(items[0]).toEqual({ eve_type_id: 644, quantity: 3, fit_eft: eft });
  expect(items[1]).toEqual({ eve_type_id: 645, quantity: 1 });
});

test("only ship lines offer Fitting included", async () => {
  const html = await render_create();

  expect(html).toContain('x-show="line.is_ship"');
  expect(html).toContain('"type_id":644,"name":"Typhoon","is_ship":true');
  expect(html).toContain('"type_id":519,"name":"Gyrostabilizer II","is_ship":false');
});

test("without the SDE every line offers Fitting included", async () => {
  vi.mocked(ship_type_ids).mockRejectedValueOnce(new Error("no SDE"));
  const html = await render_create();

  expect(html).toContain('"type_id":519,"name":"Gyrostabilizer II","is_ship":true');
});

test("a refused fit on a line that isn't a ship isn't kept as fitted, and only ship lines send a fit", async () => {
  const needed_by = new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10);
  const eft = "[Typhoon, Brawler]\nLarge Shield Extender II";
  vi.mocked(create_order).mockRejectedValueOnce(new Error("The fit is for a Typhoon"));
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Page, {
    request: new Request("http://localhost/industry/orders/create", {
      method: "POST",
      body: new URLSearchParams({
        needed_by,
        location_id: "1",
        character_id: "9",
        contract_to: "Builder",
        items_json: JSON.stringify([
          { eve_type_id: 644, quantity: 1 },
          { eve_type_id: 519, quantity: 1 },
        ]),
        fits_json: JSON.stringify({ 644: eft, 519: eft }),
      }),
      headers: { "content-type": "application/x-www-form-urlencoded" },
    }),
  });
  const html = (await response.text()).replaceAll("&quot;", '"').replaceAll("&amp;", "&");

  expect(html).toMatch(/"eve_type_id":644,[^}]*"is_ship":true,"fitting_included":true/);
  expect(html).toMatch(/"eve_type_id":519,[^}]*"is_ship":false,"fitting_included":false/);
  expect(html).toContain("if (line.is_ship && line.fitting_included && line.fit_eft.trim())");
});
