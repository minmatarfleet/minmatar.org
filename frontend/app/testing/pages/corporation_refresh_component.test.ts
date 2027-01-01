// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_corporation_refresh = vi.fn();
const refresh_corporation = vi.fn();
vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_refresh: (...args: unknown[]) => get_corporation_refresh(...args),
  refresh_corporation: (...args: unknown[]) => refresh_corporation(...args),
}));

import CorporationRefresh from "@/pages/partials/corporation_refresh_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/corporation_refresh_component/?corporation_id=98000001";

let toast: unknown;
async function render(method = "GET") {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(CorporationRefresh, {
    request: new Request(URL, { method, headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
  });
  toast = JSON.parse(response.headers.get("HX-Trigger") ?? "{}")["toast:show"];
  return response.text();
}

beforeEach(() => {
  get_corporation_refresh.mockReset();
  refresh_corporation.mockReset();
});

test("shows when ESI last read the corporation", async () => {
  get_corporation_refresh.mockResolvedValue({ esi_refreshed_at: "2026-12-01T10:00:00Z" });
  const html = await render();

  expect(html).toContain('id="corporation-refresh"');
  expect(html).toContain("Last read from ESI");
  expect(html).toContain("2026-12-01T10:00:00.000Z");
  expect(html).not.toContain("Not read from ESI yet.");
});

test("a corporation ESI never read says so", async () => {
  get_corporation_refresh.mockResolvedValue({ esi_refreshed_at: null });
  const html = await render();

  expect(html).toContain("Not read from ESI yet.");
});

test("a queued refresh says it runs in the background, and keeps the button off", async () => {
  refresh_corporation.mockResolvedValue({ queued: true, esi_refreshed_at: "2026-12-01T10:00:00Z" });
  const html = await render("POST");

  expect(toast).toEqual({ text: "Refreshing in the background" });
  expect(html).toMatch(/<button[^>]*disabled/);
  expect(get_corporation_refresh).not.toHaveBeenCalled();
});

test("a refresh inside the cooldown says so and keeps the button off", async () => {
  refresh_corporation.mockResolvedValue({ queued: false, esi_refreshed_at: "2026-12-01T10:00:00Z" });
  const html = await render("POST");

  expect(toast).toEqual({ text: "Refreshed less than 10 minutes ago. Try again later", tone: "failed" });
  expect(html).not.toContain('role="alert"');
  expect(html).toMatch(/<button[^>]*disabled/);
});

test("the help line doesn't promise an in-game change shows at once", async () => {
  get_corporation_refresh.mockResolvedValue({ esi_refreshed_at: null });
  const html = await render();

  expect(html).toContain("In-game changes can take a while to show.");
  expect(html).not.toContain("Refresh to see an in-game change now");
});

test("a pilot without access is refused", async () => {
  get_corporation_refresh.mockRejectedValue(new Error("Not authorised"));
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(CorporationRefresh, {
    request: new Request(URL, { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
  });

  expect(response.status).toBe(403);
});

test("an API failure renders ErrorRefetch instead of the section", async () => {
  get_corporation_refresh.mockRejectedValue(new Error("Refresh status not loaded (502)"));
  const html = await render();

  expect(html).toContain("Refresh status not loaded (502)");
  expect(html).not.toContain('id="corporation-refresh"');
});
