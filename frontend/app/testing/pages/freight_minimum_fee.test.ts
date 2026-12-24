// @vitest-environment node
/**
 * Under a standard route's minimum fee the quote partial says so at the Volume
 * field (#3833): a box in the field's status region, in place of the "Maximum
 * of" hint, and "Minimum fee, 50,000 m³" in the summary.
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

import Partial from "../../src/pages/partials/freight_quote_component.astro";
import { get_freight_quote } from "@helpers/api.minmatar.org/freights";
import { core_freight_quote, freeform_freight_quote } from "../../rust/fixtures/features/freight";

const quote = vi.mocked(get_freight_quote);

// Jita → Amamake in production: 20M at 400 ISK/m³.
const under_minimum = {
  ...core_freight_quote,
  m3: 10_000,
  max_m3: 350_000,
  isk_per_m3: 400,
  reward: 35_000_000,
  breakdown: { ...core_freight_quote.breakdown, volume_cost: 20_000_000, min_fee: 20_000_000 },
};

async function render({ m3 = "10000", collateral = "1b", volume_locked = "0" } = {}) {
  const container = await AstroContainer.create();
  const query = new URLSearchParams({ from_location: "60003760", to_location: "60008494", from_system: "30000142", to_system: "30002537", m3, collateral, volume_locked });
  return container.renderToString(Partial, {
    request: new Request(`http://localhost/partials/freight_quote_component/?${query}`),
  });
}

beforeEach(() => {
  quote.mockReset();
  quote.mockResolvedValue({ quote: under_minimum });
});

test("under the minimum, the box takes the hint's place and the summary names the fee", async () => {
  const html = await render();
  expect(html).toContain("Paying the 50,000 m³ minimum");
  expect(html).toContain("Add 40,000 m³ for the same fee.");
  expect(html).not.toContain("Maximum of 350,000 m³.");
  expect(html).toContain("Minimum fee, 50,000 m³");
  expect(html).not.toContain("Cargo size");
  // Swapped inside the field's status region, which stays in the page.
  expect(html).toMatch(/<div id="freight-m3-minimum" hx-swap-oob="innerHTML"[^>]*><div/);
});

test("at the minimum, the box empties and the hint and Cargo size come back", async () => {
  quote.mockResolvedValue({ quote: { ...under_minimum, m3: 50_000 } });
  const html = await render({ m3: "50000" });
  expect(html).not.toContain("for the same fee");
  expect(html).toMatch(/<div id="freight-m3-minimum" hx-swap-oob="innerHTML"[^>]*><\/div>/);
  expect(html).toContain("Maximum of 350,000 m³.");
  expect(html).toContain("Cargo size");
});

test("no volume typed shows no box", async () => {
  quote.mockResolvedValue({ quote: { ...under_minimum, m3: 0 } });
  const html = await render({ m3: "" });
  expect(html).not.toContain("for the same fee");
  expect(html).toContain("Maximum of 350,000 m³.");
});

test("a volume with no collateral yet still shows the box", async () => {
  expect(await render({ collateral: "" })).toContain("Add 40,000 m³ for the same fee.");
});

test("a full load that is still under the minimum has nothing to add: the hint stays", async () => {
  quote.mockResolvedValue({ quote: { ...under_minimum, m3: 40_000, max_m3: 40_000 } });
  const html = await render({ m3: "40000" });
  expect(html).not.toContain("for the same fee");
  expect(html).toContain("Maximum of 40,000 m³.");
  expect(html).toContain("Minimum fee, 50,000 m³");
});

test("a swap from a full-load route re-renders the field with the box in it", async () => {
  const html = await render({ volume_locked: "1" });
  expect(html).toMatch(/<div id="freight-m3-minimum" role="status"[^>]*><div/);
  expect(html).toContain("Add 40,000 m³ for the same fee.");
});

test("a swap to a full-load route leaves the region empty", async () => {
  quote.mockResolvedValue({ quote: freeform_freight_quote });
  const html = await render();
  expect(html).toMatch(/<div id="freight-m3-minimum" role="status"[^>]*><\/div>/);
  expect(html).toContain("This route only allows full loads.");
});
