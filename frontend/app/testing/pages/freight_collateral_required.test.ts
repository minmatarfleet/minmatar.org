// @vitest-environment node
/**
 * A freight contract needs collateral: with none (or 0) the quote partial
 * doesn't price the haul or offer the contract instructions, and the contract
 * page refuses it. A contract went out with no collateral because the
 * calculator priced an empty box.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/api.minmatar.org/freights", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/freights")>()),
  get_freight_quote: vi.fn(),
  get_freight_standard_routes: vi.fn(async () => []),
  get_freight_popular_routes: vi.fn(async () => []),
}));

import Contract from "../../src/pages/market/freight/contract.astro";
import Partial from "../../src/pages/partials/freight_quote_component.astro";
import { get_freight_quote } from "@helpers/api.minmatar.org/freights";
import { core_freight_quote } from "../../rust/fixtures/features/freight";

const quote = vi.mocked(get_freight_quote);
const BASE = "from_location=60003760&to_location=60008494&from_system=30000142&to_system=30002537&m3=20000&volume_locked=0";

async function render_quote(collateral: string) {
  const container = await AstroContainer.create();
  return container.renderToString(Partial, {
    request: new Request(`http://localhost/partials/freight_quote_component/?${BASE}&collateral=${collateral}`),
  });
}

beforeEach(() => {
  quote.mockReset();
  quote.mockResolvedValue({ quote: core_freight_quote });
});

test("an empty collateral asks for it and offers no price or instructions", async () => {
  const html = await render_quote("");
  expect(html).toContain("Type the collateral to see a price.");
  expect(html).not.toContain("24,000,000");
  expect(html).toMatch(/<button[^>]*\sdisabled[\s>][^>]*>[\s\S]*?Get contract instructions/);
});

test("a typed 0 shows the error at the collateral field", async () => {
  const html = await render_quote("0");
  expect(html).toContain("Collateral must be more than 0.");
  expect(html).toContain("Type the collateral to see a price.");
});

test("a collateral prices the haul and enables the contract instructions", async () => {
  const html = await render_quote("1b");
  expect(html).not.toContain("Type the collateral to see a price.");
  expect(html).not.toContain("Collateral must be more than 0.");
  expect(html).toContain("24,000,000");
});

async function post_contract(fields: Record<string, string>) {
  const container = await AstroContainer.create();
  return container.renderToResponse(Contract, {
    request: new Request("http://localhost/market/freight/contract/", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(fields),
    }),
  });
}

test("the contract page refuses a 0 collateral without pricing it", async () => {
  const response = await post_contract({ from_location: "60003760", to_location: "60008494", m3: "20000", collateral: "0" });
  expect(response.status).toBe(302);
  expect(response.headers.get("location")).toContain("/market/freight/calculator");
  expect(quote).not.toHaveBeenCalled();
});

test("the contract page refuses an empty collateral", async () => {
  const response = await post_contract({ from_location: "60003760", to_location: "60008494", m3: "20000", collateral: "" });
  expect(response.status).toBe(302);
  expect(quote).not.toHaveBeenCalled();
});
