// @vitest-environment node
/**
 * The freight calculator's preset stations: chips under From and To. Every
 * quote refreshes both rows out of band, leaving out the stations in the
 * other end's system (a haul inside one system can't be quoted). Picking one
 * re-renders that end's row alone with the station picked, then re-quotes.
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
  get_freight_presets: vi.fn(),
  get_freight_destinations: vi.fn(),
}));

import QuotePartial from "../../src/pages/partials/freight_quote_component.astro";
import RoutePartial from "../../src/pages/partials/freight_route_component.astro";
import {
  get_freight_destinations,
  get_freight_presets,
  get_freight_quote,
} from "@helpers/api.minmatar.org/freights";
import {
  amamake_destinations,
  core_freight_quote,
  freight_presets,
} from "../../rust/fixtures/features/freight";

const presets = vi.mocked(get_freight_presets);
const JITA = "30000142";
const AMAMAKE = "30002537";
const JITA_44 = "60003760";
const AMAMAKE_KEEPSTAR = "1022167642188";

async function render(component: typeof QuotePartial, url: string) {
  const container = await AstroContainer.create();
  return container.renderToString(component, { request: new Request(url) });
}

const quote_url = `http://localhost/partials/freight_quote_component/?from_location=${JITA_44}&to_location=${AMAMAKE_KEEPSTAR}&from_system=${JITA}&to_system=${AMAMAKE}&m3=20000&collateral=1b&volume_locked=0`;

/** The chip labels inside one preset row. */
function chips(html: string, side: "from" | "to"): string[] {
  const row = html.match(new RegExp(`<div[^>]*id="freight-presets-${side}"[\\s\\S]*?</div>\\s*</div>`))?.[0] ?? "";
  return [...row.matchAll(/<button[^>]*>([^<]*)<\/button>/g)].map((match) => match[1].trim());
}

beforeEach(() => {
  presets.mockReset();
  presets.mockResolvedValue(freight_presets);
  vi.mocked(get_freight_quote).mockResolvedValue({ quote: core_freight_quote });
  vi.mocked(get_freight_destinations).mockResolvedValue(amamake_destinations);
});

describe("freight presets", () => {
  test("each quote refreshes both rows, without the other end's system", async () => {
    const html = await render(QuotePartial, quote_url);
    expect(html).toMatch(/id="freight-presets-from"[^>]*hx-swap-oob="true"/);
    expect(chips(html, "from")).toEqual(["Jita 4-4", "Huola Freeport", "Auner Guru Forge"]);
    expect(chips(html, "to")).toEqual(["Amamake Keepstar", "Huola Freeport", "Auner Guru Forge"]);
    expect(html).toMatch(/aria-pressed="true"[^>]*>\s*Jita 4-4/);
  });

  test("the quote still renders when the presets fail", async () => {
    presets.mockRejectedValue(new Error("down"));
    const html = await render(QuotePartial, quote_url);
    expect(html).toContain("24,000,000");
    expect(chips(html, "from")).toEqual([]);
    expect(html).toContain('id="freight-presets-from"');
  });

  test("picking a preset re-renders only that end, picked, and re-quotes", async () => {
    const html = await render(
      RoutePartial,
      `http://localhost/partials/freight_route_component/?side=to&to_system=${AMAMAKE}&to_system_name=Amamake&to_location=${AMAMAKE_KEEPSTAR}`,
    );
    expect(html).toContain('id="freight-to-end"');
    expect(html).not.toContain('id="freight-from-end"');
    expect(html).not.toContain('id="freight-route-ends"');
    expect(html).toMatch(new RegExp(`name="to_location"[^>]*value="${AMAMAKE_KEEPSTAR}"`));
    expect(html).toMatch(/hx-get="[^"]*freight_quote_component"[^>]*hx-trigger="load"/);
    expect(vi.mocked(get_freight_destinations)).toHaveBeenCalledWith(30002537, "token");
  });
});

describe("freight route rows", () => {
  // Safari keeps a <legend> out of its fieldset's grid, which pushed the
  // system field into the narrow label column.
  test("a row is a labelled group, so Safari keeps its label in the grid", async () => {
    const html = await render(
      RoutePartial,
      `http://localhost/partials/freight_route_component/?side=to&to_system=${AMAMAKE}&to_system_name=Amamake&to_location=${AMAMAKE_KEEPSTAR}`,
    );
    expect(html).not.toMatch(/<(fieldset|legend)[\s>]/);
    expect(html).toMatch(/id="freight-to-end"[^>]*role="group"[^>]*aria-labelledby="freight-to-label"/);
    expect(html).toMatch(/<span[^>]*id="freight-to-label"[^>]*>\s*To\s*<\/span>/);
  });
});
