// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const schedule_account_deletion = vi.fn();
const get_account_deletion = vi.fn();
vi.mock("@helpers/api.minmatar.org/authentication", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/authentication")>()),
  schedule_account_deletion: (...args: unknown[]) => schedule_account_deletion(...args),
  get_account_deletion: (...args: unknown[]) => get_account_deletion(...args),
}));
const get_primary_characters = vi.fn();
vi.mock("@helpers/api.minmatar.org/characters", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/characters")>()),
  get_primary_characters: (...args: unknown[]) => get_primary_characters(...args),
}));

import AccountDeletion from "@/pages/partials/account_deletion_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "pilot" }).encode();
const URL = "http://localhost:4321/partials/account_deletion_component/?view=confirm&action=delete";
const SUMMARY = { characters: 2, srp_requests: 0, discord_tag: null, discord_roles: 0 };

async function post(confirm: string, htmx = true) {
  const container = await AstroContainer.create();
  const body = new URLSearchParams({ confirm });
  return container.renderToResponse(AccountDeletion, {
    request: new Request(URL, {
      method: "POST",
      body,
      headers: {
        cookie: `auth_token=${AUTH_TOKEN}`,
        "content-type": "application/x-www-form-urlencoded",
        ...(htmx ? { "HX-Request": "true" } : {}),
      },
    }),
  });
}

beforeEach(() => {
  schedule_account_deletion.mockReset();
  get_account_deletion.mockReset();
  get_primary_characters.mockReset();
  get_primary_characters.mockResolvedValue({ character_name: "Vosk Arran" });
  get_account_deletion.mockResolvedValue({ pending: false, delete_after: null, days: 7, summary: SUMMARY });
  schedule_account_deletion.mockResolvedValue({ pending: true, delete_after: "2026-12-07T00:00:00Z", days: 7, summary: SUMMARY });
});

test("a POST that isn't htmx (a form on another site) is refused", async () => {
  const response = await post("Vosk Arran", false);
  expect(response.status).toBe(403);
  expect(schedule_account_deletion).not.toHaveBeenCalled();
});

test("the wrong name doesn't schedule anything", async () => {
  const response = await post("someone else");
  expect(schedule_account_deletion).not.toHaveBeenCalled();
  expect(await response.text()).toContain("Type Vosk Arran exactly");
});

test("the main's name schedules the deletion and signs out", async () => {
  const response = await post(" Vosk Arran ");
  expect(schedule_account_deletion).toHaveBeenCalledOnce();
  expect(response.headers.get("HX-Redirect")).toBeTruthy();
});
