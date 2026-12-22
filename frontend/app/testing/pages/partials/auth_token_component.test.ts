// The account page's Auth token row: the token reaches the page only when the
// pilot presses Show, through this htmx partial.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

const user = vi.hoisted(() => ({ auth_token: "the-token" as string | null }));
vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: user.auth_token, user: user.auth_token ? { user_id: 1 } : null }),
}));

import Partial from "../../../src/pages/partials/auth_token_component.astro";

const get = async (headers: Record<string, string> = { "HX-Request": "true" }, method = "GET") => {
  const container = await AstroContainer.create();
  return container.renderToResponse(Partial, {
    request: new Request("http://localhost/partials/auth_token_component/", { method, headers }),
  });
};

beforeEach(() => {
  user.auth_token = "the-token";
});

test("the pilot's own htmx request gets the token to copy, never cached", async () => {
  const response = await get();
  expect(response.status).toBe(200);
  expect(response.headers.get("Cache-Control")).toBe("no-store");
  const html = await response.text();
  expect(html).toContain("the-token");
  expect(html).toContain('id="copy-auth-token"');
});

test("a signed-out visitor gets nothing", async () => {
  user.auth_token = null;
  const response = await get();
  expect(response.status).toBe(403);
  expect(await response.text()).not.toContain("the-token");
});

test("a plain page load, a link or a form post gets nothing", async () => {
  for (const [headers, method] of [[{}, "GET"], [{ "HX-Request": "true" }, "POST"]] as const) {
    const response = await get(headers, method);
    expect(response.status).toBe(404);
    expect(await response.text()).not.toContain("the-token");
  }
});
