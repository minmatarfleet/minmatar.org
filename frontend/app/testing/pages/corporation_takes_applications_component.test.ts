// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_corporation_member_access = vi.fn();
const set_corporation_takes_applications = vi.fn();
vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_member_access: (...args: unknown[]) => get_corporation_member_access(...args),
  set_corporation_takes_applications: (...args: unknown[]) => set_corporation_takes_applications(...args),
}));

import TakesApplications from "@/pages/partials/corporation_takes_applications_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/corporation_takes_applications_component/?corporation_id=98000001";
const ACCESS = { can_edit_settings: true, can_view_members: true, can_view_economics: true, recruitment_active: true };

function request(on?: boolean) {
  const headers = { cookie: `auth_token=${AUTH_TOKEN}` };
  if (on === undefined) return new Request(URL, { headers });
  const body = new FormData();
  body.set("form", "1");
  if (on) body.set("takes_applications", "on");
  return new Request(URL, { method: "POST", headers, body });
}

async function render(on?: boolean) {
  const container = await AstroContainer.create();
  return container.renderToResponse(TakesApplications, { request: request(on) });
}

const is_on = (html: string) => /<input[^>]*name="takes_applications"[^>]*checked/.test(html);

beforeEach(() => {
  get_corporation_member_access.mockReset();
  set_corporation_takes_applications.mockReset();
  get_corporation_member_access.mockResolvedValue(ACCESS);
});

test("the switch shows whether the corporation takes applications", async () => {
  expect(is_on(await (await render()).text())).toBe(true);
  get_corporation_member_access.mockResolvedValue({ ...ACCESS, recruitment_active: false });
  expect(is_on(await (await render()).text())).toBe(false);
});

test("switching it off saves that and says nobody new can apply", async () => {
  set_corporation_takes_applications.mockResolvedValue({ recruitment_active: false });
  const response = await render(false);
  const html = await response.text();

  expect(set_corporation_takes_applications).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, false);
  expect(response.headers.get("HX-Trigger")).toBe('{"toast:show":{"text":"Nobody new can apply"}}');
  expect(is_on(html)).toBe(false);
});

test("switching it on saves that", async () => {
  set_corporation_takes_applications.mockResolvedValue({ recruitment_active: true });
  const response = await render(true);
  const html = await response.text();

  expect(set_corporation_takes_applications).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, true);
  expect(response.headers.get("HX-Trigger")).toBe('{"toast:show":{"text":"Pilots can apply"}}');
  expect(is_on(html)).toBe(true);
});

test("a save the API errors on keeps the choice and says so", async () => {
  set_corporation_takes_applications.mockRejectedValue(new Error("Error 502"));
  const response = await render(false);
  const html = await response.text();

  expect(response.status).toBe(200);
  expect(html).toContain('role="alert"');
  expect(html).toContain("t save. Try again.");
  expect(is_on(html)).toBe(false);
});

test("loading the section without edit rights is refused", async () => {
  get_corporation_member_access.mockResolvedValue({ ...ACCESS, can_edit_settings: false });
  expect((await render()).status).toBe(403);
});
