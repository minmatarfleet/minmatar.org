// @vitest-environment node
/**
 * Discount codes in the freight checkout: the quote partial refreshes the
 * code's status out of band, and "Get contract instructions" logs the quote.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { afterAll, beforeAll, beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/sde/map", async (original) => ({
  ...(await original<typeof import("@helpers/sde/map")>()),
  get_system_security: vi.fn(async () => 0.4),
}));
vi.mock("@helpers/api.minmatar.org/freights", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/freights")>()),
  get_freight_quote: vi.fn(),
  get_freight_standard_routes: vi.fn(async () => []),
  get_freight_popular_routes: vi.fn(async () => []),
  record_freight_discount_quote: vi.fn(),
}));

import QuotePartial from "../../src/pages/partials/freight_quote_component.astro";
import UsePartial from "../../src/pages/partials/freight_discount_use_component.astro";
import {
  get_freight_quote,
  record_freight_discount_quote,
} from "@helpers/api.minmatar.org/freights";
import { discounted_freight_quote } from "../../rust/fixtures/features/freight";

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date("2026-12-28T12:00:00Z")); });
afterAll(() => { vi.useRealTimers(); });

const quote = vi.mocked(get_freight_quote);
const record = vi.mocked(record_freight_discount_quote);

async function respond(component: typeof QuotePartial, request: Request) {
  const container = await AstroContainer.create();
  return container.renderToResponse(component, { request });
}

const quote_url = "http://localhost/partials/freight_quote_component/?from_location=60003760&to_location=1022167642188&m3=20000&collateral=1b&discount_code=winter20";

const use = (body: Record<string, string>) =>
  new Request("http://localhost/partials/freight_discount_use_component/", {
    method: "POST",
    body: new URLSearchParams(body),
  });

beforeEach(() => {
  quote.mockReset();
  record.mockReset();
  quote.mockResolvedValue({ quote: discounted_freight_quote });
});

describe("freight discount codes", () => {
  test("the visitor's address goes with the quote and the log", async () => {
    const headers = { "x-forwarded-for": "203.0.113.9, 10.0.0.2" };
    vi.stubEnv("EDGE_PROXY_HOPS", "1");
    await respond(QuotePartial, new Request(quote_url, { headers }));
    const body = new URLSearchParams({ from_location: "60003760", to_location: "1022167642188", discount_code: "winter20" });
    await respond(UsePartial, new Request("http://localhost/partials/freight_discount_use_component/", { method: "POST", body, headers }));
    vi.unstubAllEnvs();
    expect(quote.mock.calls[0][6]).toEqual({ "X-Forwarded-For": "203.0.113.9" });
    expect(record.mock.calls[0][2]).toEqual({ "X-Forwarded-For": "203.0.113.9" });
  });

  test("a code tried too often says so", async () => {
    quote.mockResolvedValue({ quote: { ...discounted_freight_quote, discount: { code: "WINTER20", error: "rate_limited", percent: 0, amount: 0, last_day: null } } });
    const html = await (await respond(QuotePartial, new Request(quote_url))).text();
    expect(html).toContain("Too many codes tried. Try again in a minute.");
  });

  test("the quote is asked with the code and refreshes its status", async () => {
    const html = await (await respond(QuotePartial, new Request(quote_url))).text();
    expect(quote.mock.calls[0][5]).toMatchObject({ discount_code: "WINTER20" });
    expect(html).toMatch(/id="freight-discount-status"[^>]*hx-swap-oob="true"/);
    expect(html).toContain("20% off the total. Valid until Thu 31 Dec.");
    expect(html).toContain("Keep WINTER20 in the description.");
  });

  test("opening the instructions logs the haul", async () => {
    const response = await respond(UsePartial, use({ from_location: "60003760", to_location: "1022167642188", m3: "20000", collateral: "1000000000", express: "true", discount_code: "WINTER20" }));
    expect(response.status).toBe(204);
    expect(record).toHaveBeenCalledWith(expect.objectContaining({ origin_location_id: 60003760, destination_location_id: 1022167642188, m3: 20000, express: true, discount_code: "WINTER20" }), "token", {});
  });

  test("a failed log still answers, and no code logs nothing", async () => {
    record.mockRejectedValue(new Error("down"));
    expect((await respond(UsePartial, use({ from_location: "1", to_location: "2", discount_code: "WINTER20" }))).status).toBe(204);
    record.mockReset();
    await respond(UsePartial, use({ from_location: "1", to_location: "2" }));
    expect(record).not.toHaveBeenCalled();
  });
});
