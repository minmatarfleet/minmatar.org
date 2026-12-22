// @vitest-environment node
/**
 * The freight calculator's popular routes: one row of chips. Every quote
 * refreshes it out of band, with the route between the picked stations as the
 * selected chip. Picking one re-renders From and To filled in, then re-quotes.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, describe, expect, test, vi } from "vitest";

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
  get_freight_popular_routes: vi.fn(),
  get_freight_destinations: vi.fn(),
}));

import QuotePartial from "../../src/pages/partials/freight_quote_component.astro";
import RoutePartial from "../../src/pages/partials/freight_route_component.astro";
import {
  get_freight_destinations,
  get_freight_popular_routes,
  get_freight_quote,
} from "@helpers/api.minmatar.org/freights";
import {
  amamake_destinations,
  core_freight_quote,
  jita_destinations,
  freight_popular_routes,
} from "../../rust/fixtures/features/freight";

const popular = vi.mocked(get_freight_popular_routes);
const JITA = "30000142";
const AMAMAKE = "30002537";
const JITA_44 = "60003760";
const AMAMAKE_KEEPSTAR = "1022167642188";

async function render(component: typeof QuotePartial, url: string) {
  const container = await AstroContainer.create();
  return container.renderToString(component, { request: new Request(url) });
}

const quote_url = `http://localhost/partials/freight_quote_component/?from_location=${JITA_44}&to_location=${AMAMAKE_KEEPSTAR}&from_system=${JITA}&to_system=${AMAMAKE}&m3=20000&collateral=1b&volume_locked=0`;

/** The chips of the popular routes row: label and whether it is selected. */
function chips(html: string): [string, string][] {
  const row = html.match(/<div[^>]*id="freight-popular-routes"[\s\S]*?<\/div>\s*<\/div>/)?.[0] ?? "";
  return [...row.matchAll(/<button[^>]*aria-pressed="(\w+)"[^>]*>([^<]*)<\/button>/g)].map((match) => [match[2].trim(), match[1]]);
}

beforeEach(() => {
  popular.mockReset();
  popular.mockResolvedValue(freight_popular_routes);
  vi.mocked(get_freight_quote).mockResolvedValue({ quote: core_freight_quote });
  vi.mocked(get_freight_destinations).mockResolvedValue(amamake_destinations);
});

const route_url = `http://localhost/partials/freight_route_component/?from_system=${JITA}&from_system_name=Jita&from_location=${JITA_44}&to_system=${AMAMAKE}&to_system_name=Amamake&to_location=${AMAMAKE_KEEPSTAR}`;

describe("freight popular routes", () => {
  test("each quote refreshes the row, with the picked route selected", async () => {
    const html = await render(QuotePartial, quote_url);
    expect(html).toMatch(/id="freight-popular-routes"[^>]*hx-swap-oob="true"/);
    expect(chips(html)).toEqual([
      ["Jita → Amamake", "true"],
      ["Amamake → Jita", "false"],
      ["Huola → Amamake", "false"],
      ["Jita → Auner", "false"],
    ]);
  });

  test("the quote still renders when the popular routes fail", async () => {
    popular.mockRejectedValue(new Error("down"));
    const html = await render(QuotePartial, quote_url);
    expect(html).toContain("24,000,000");
    expect(chips(html)).toEqual([]);
    expect(html).toContain('id="freight-popular-routes"');
  });

  test("picking a route fills in both ends and re-quotes", async () => {
    vi.mocked(get_freight_destinations).mockImplementation(async (system_id) =>
      String(system_id) === JITA ? jita_destinations : amamake_destinations);
    const html = await render(RoutePartial, route_url);
    expect(html).toMatch(new RegExp(`name="from_location"[^>]*value="${JITA_44}"`));
    expect(html).toMatch(new RegExp(`name="to_location"[^>]*value="${AMAMAKE_KEEPSTAR}"`));
    expect(html).toMatch(/hx-get="[^"]*freight_quote_component"[^>]*hx-trigger="load"/);
  });
});

describe("freight route rows", () => {
  // Safari keeps a <legend> out of its fieldset's grid, which pushed the
  // system field into the narrow label column.
  test("a row is a labelled group, so Safari keeps its label in the grid", async () => {
    const html = await render(
      RoutePartial,
      route_url,
    );
    expect(html).not.toMatch(/<(fieldset|legend)[\s>]/);
    expect(html).toMatch(/id="freight-to-end"[^>]*role="group"[^>]*aria-labelledby="freight-to-label"/);
    expect(html).toMatch(/<span[^>]*id="freight-to-label"[^>]*>\s*To\s*<\/span>/);
  });
});
