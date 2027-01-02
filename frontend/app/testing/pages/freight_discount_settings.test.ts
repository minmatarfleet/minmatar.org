// @vitest-environment node
/**
 * Freight settings, Discount codes: what each form on the partial asks the API,
 * and what it shows when a code can't be made.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: vi.fn(async () => ({})),
  can: vi.fn(() => true),
}));
vi.mock("@helpers/api.minmatar.org/freight_routes", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/freight_routes")>()),
  get_freight_discount_codes: vi.fn(),
  get_freight_discount_code: vi.fn(),
  add_freight_discount_code: vi.fn(),
  patch_freight_discount_code: vi.fn(),
  get_freight_manage_routes: vi.fn(async () => ({ routes: [], locations: [] })),
}));

import Partial from "../../src/pages/partials/freight_settings_component.astro";
import {
  add_freight_discount_code,
  get_freight_discount_code,
  get_freight_discount_codes,
  patch_freight_discount_code,
} from "@helpers/api.minmatar.org/freight_routes";
import { winter_code, winter_code_detail } from "../../rust/fixtures/features/freight-discounts";

const base = "http://localhost/partials/freight_settings_component/?part=discounts";

let said: string | null = null;

async function render(url: string, body?: Record<string, string>) {
  const container = await AstroContainer.create();
  const request = new Request(url, body ? { method: "POST", body: new URLSearchParams(body) } : undefined);
  const response = await container.renderToResponse(Partial, { request });
  said = response.headers.get("HX-Trigger");
  return response.text();
}

const create = { action: "create", code: "spring15", percent: "15", last_day: "2099-01-31", scope: "all" };

beforeEach(() => {
  vi.mocked(get_freight_discount_codes).mockResolvedValue([winter_code]);
  vi.mocked(get_freight_discount_code).mockReset().mockResolvedValue(winter_code_detail);
  vi.mocked(add_freight_discount_code).mockReset().mockResolvedValue({ ...winter_code, code: "SPRING15" });
  vi.mocked(patch_freight_discount_code).mockReset();
});

describe("freight discount settings", () => {
  test("lists the codes", async () => {
    expect(await render(base)).toContain("WINTER20");
  });

  test("makes a code and says so", async () => {
    const html = await render(base, create);
    expect(add_freight_discount_code).toHaveBeenCalledWith("token", { code: "SPRING15", percent: 15, last_day: "2099-01-31", all_routes: true, route_ids: [] });
    expect(said).toContain("SPRING15 created");
  });

  test("keeps what was typed when a box can't be sent", async () => {
    const html = await render(base, { ...create, percent: "200" });
    expect(add_freight_discount_code).not.toHaveBeenCalled();
    expect(html).toContain("The discount is a whole number from 1 to 100.");
    expect(html).toMatch(/value="spring15"/);
  });

  test("switches a code and moves its last day", async () => {
    await render(base, { action: "switch", id: "1", active: "false" });
    expect(patch_freight_discount_code).toHaveBeenLastCalledWith("token", 1, { active: false });
    await render(`${base}&code=1`, { action: "last_day", id: "1", last_day: "2099-02-28" });
    expect(patch_freight_discount_code).toHaveBeenLastCalledWith("token", 1, { last_day: "2099-02-28" });
  });

  test("opens one code, or says it doesn't exist", async () => {
    expect(await render(`${base}&code=1`)).toContain("Pilot E");
    vi.mocked(get_freight_discount_code).mockResolvedValue(null as never);
    expect(await render(`${base}&code=9`)).toContain("That code doesn’t exist");
  });
});
