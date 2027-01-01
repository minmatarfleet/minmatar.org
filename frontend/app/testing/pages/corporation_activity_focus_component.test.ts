// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_corporation_member_access = vi.fn();
const set_corporation_activity_focus = vi.fn();
vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_member_access: (...args: unknown[]) => get_corporation_member_access(...args),
  set_corporation_activity_focus: (...args: unknown[]) => set_corporation_activity_focus(...args),
}));

import ActivityFocus from "@/pages/partials/corporation_activity_focus_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/corporation_activity_focus_component/?corporation_id=98000001";
const ACCESS = { can_edit_settings: true, can_view_members: true, can_view_economics: true, activity_focus: "pvp" };

function request(focus?: string) {
  const headers = { cookie: `auth_token=${AUTH_TOKEN}` };
  if (focus === undefined) return new Request(URL, { headers });
  const body = new FormData();
  body.set("activity_focus", focus);
  return new Request(URL, { method: "POST", headers, body });
}

async function render(focus?: string) {
  const container = await AstroContainer.create();
  return container.renderToResponse(ActivityFocus, { request: request(focus) });
}

beforeEach(() => {
  get_corporation_member_access.mockReset();
  set_corporation_activity_focus.mockReset();
  get_corporation_member_access.mockResolvedValue(ACCESS);
});

test("a saved focus says so and reloads the Members tab", async () => {
  set_corporation_activity_focus.mockResolvedValue({ activity_focus: "mining" });
  const response = await render("mining");
  const html = await response.text();

  expect(response.status).toBe(200);
  expect(set_corporation_activity_focus).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, "mining");
  expect(response.headers.get("HX-Trigger")).toBe('{"toast:show":{"text":"Members view saved"}}');
  expect(html).toContain("focus=mining");
});

test("a save the API errors on (5xx or network) shows Couldn't save in the form", async () => {
  set_corporation_activity_focus.mockRejectedValue(new Error("Error 502"));
  const response = await render("mining");
  const html = await response.text();

  expect(response.status).toBe(200);
  expect(html).toContain('id="corporation-activity-focus"');
  expect(html).toContain('role="alert"');
  expect(html).toContain("t save. Try again.");
  expect(html).not.toContain("hx-swap-oob");
});

test("a pilot who lost director rights mid-save gets the error, not a broken swap", async () => {
  set_corporation_activity_focus.mockResolvedValue(null);
  get_corporation_member_access.mockResolvedValue({ ...ACCESS, can_edit_settings: false });
  const response = await render("both");
  const html = await response.text();

  expect(response.status).toBe(200);
  expect(html).toContain("t save. Try again.");
});

test("a value the form doesn't offer isn't sent", async () => {
  const response = await render("industry");
  const html = await response.text();

  expect(set_corporation_activity_focus).not.toHaveBeenCalled();
  expect(html).toContain("t save. Try again.");
});

test("loading the section without edit rights is refused", async () => {
  get_corporation_member_access.mockResolvedValue({ ...ACCESS, can_edit_settings: false });
  const response = await render();

  expect(response.status).toBe(403);
});
