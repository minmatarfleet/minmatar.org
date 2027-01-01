// @vitest-environment node
/**
 * Freight settings, Service settings and Change log: what the form asks the
 * API, what it shows when a box can't be sent, and the log's rows.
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
  get_freight_service_settings: vi.fn(),
  patch_freight_service_settings: vi.fn(),
  get_freight_change_log: vi.fn(),
}));

import Partial from "../../src/pages/partials/freight_settings_component.astro";
import {
  get_freight_change_log,
  get_freight_service_settings,
  patch_freight_service_settings,
} from "@helpers/api.minmatar.org/freight_routes";
import type { FreightChangeLogPage, FreightServiceSettings } from "@dtypes/api.minmatar.org";

const settings: FreightServiceSettings = {
  corporation_id: 98705678,
  default_max_m3: null,
  default_max_collateral: 10_000_000_000,
  default_expiration_days: 3,
  default_days_to_complete: 3,
  quote_disclaimer: "Prices may change.",
  updated_at: "2026-12-01T10:00:00Z",
  updated_by_name: "Chief One",
  can_edit_corporation: true,
};
const log: FreightChangeLogPage = {
  total: 2,
  entries: [
    { id: 2, created_at: "2026-12-02T11:30:00Z", user_name: "Chief One", target: "route", target_id: 4, target_label: "JITA -> AMA", action: "changed", field: "isk_per_m3", old_value: "400", new_value: "450" },
    { id: 1, created_at: "2026-12-01T09:00:00Z", user_name: "Chief One", target: "route", target_id: 4, target_label: "JITA -> AMA", action: "created", field: "", old_value: "", new_value: "" },
  ],
};

const url = (part: string) => `http://localhost/partials/freight_settings_component/?part=${part}`;

let said: string | null = null;

async function render(address: string, body?: Record<string, string>) {
  const container = await AstroContainer.create();
  const request = new Request(address, body ? { method: "POST", body: new URLSearchParams(body) } : undefined);
  const response = await container.renderToResponse(Partial, { request });
  said = response.headers.get("HX-Trigger");
  return response.text();
}

const form = {
  corporation_id: "98705678",
  default_max_m3: "",
  default_max_collateral: "10b",
  default_expiration_days: "5",
  default_days_to_complete: "6",
  quote_disclaimer: "New text",
};

beforeEach(() => {
  vi.mocked(get_freight_service_settings).mockReset().mockResolvedValue(settings);
  vi.mocked(patch_freight_service_settings).mockReset().mockResolvedValue(settings);
  vi.mocked(get_freight_change_log).mockReset().mockResolvedValue(log);
});

describe("freight service settings", () => {
  test("shows the saved settings", async () => {
    const html = await render(url("service"));
    expect(html).toContain("Prices may change.");
    expect(html).toContain("98705678");
    expect(html).toContain("Chief One");
  });

  test("shows the freight corporation read-only to a chief who is not a superuser", async () => {
    vi.mocked(get_freight_service_settings).mockResolvedValue({ ...settings, can_edit_corporation: false });
    const html = await render(url("service"));
    expect(html).toMatch(/<input[^>]*name="corporation_id"[^>]*readonly/);
    expect(html).toContain("Only a superuser can change the freight corporation.");
  });

  test("lets a superuser edit the freight corporation", async () => {
    const html = await render(url("service"));
    expect(html).not.toMatch(/<input[^>]*name="corporation_id"[^>]*readonly/);
  });

  test("saves what was typed and says so", async () => {
    const html = await render(url("service"), form);
    expect(patch_freight_service_settings).toHaveBeenCalledWith("token", {
      corporation_id: 98705678,
      default_max_m3: null,
      default_max_collateral: 10_000_000_000,
      default_expiration_days: 5,
      default_days_to_complete: 6,
      quote_disclaimer: "New text",
    });
    expect(said).toContain("Service settings saved");
  });

  test("keeps what was typed when a box can't be sent", async () => {
    const html = await render(url("service"), { ...form, default_expiration_days: "soon" });
    expect(patch_freight_service_settings).not.toHaveBeenCalled();
    expect(html).toContain("Days to accept is not a number.");
    expect(html).toContain("soon");
  });

  test("escapes the disclaimer", async () => {
    vi.mocked(get_freight_service_settings).mockResolvedValue({ ...settings, quote_disclaimer: "<script>alert(1)</script>" });
    const html = await render(url("service"));
    expect(html).not.toContain("<script>alert(1)</script>");
    expect(html).toContain("&lt;script&gt;");
  });
});

describe("freight change log", () => {
  test("lists who changed what, before and after", async () => {
    const html = await render(url("log"));
    expect(get_freight_change_log).toHaveBeenCalledWith("token", 0, 50);
    expect(html).toContain("JITA -&gt; AMA");
    expect(html).toContain("isk per m3: 400 → 450");
    expect(html).toContain("Route added");
  });

  test("asks for the page it is on", async () => {
    await render(`${url("log")}&offset=50`);
    expect(get_freight_change_log).toHaveBeenCalledWith("token", 50, 50);
  });

  test("says when nothing changed yet", async () => {
    vi.mocked(get_freight_change_log).mockResolvedValue({ total: 0, entries: [] });
    expect(await render(url("log"))).toContain("Nothing has been changed yet.");
  });
});
