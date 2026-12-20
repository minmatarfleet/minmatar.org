// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
// Settings › Discord server › Invite missing members (#3639).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_invites = vi.fn();
const send_invites = vi.fn();
const refresh_invites = vi.fn();
vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_discord_invites: (...args: unknown[]) => get_invites(...args),
  send_corporation_discord_invites: (...args: unknown[]) => send_invites(...args),
  refresh_corporation_discord_invites: (...args: unknown[]) => refresh_invites(...args),
}));

import { DiscordMemberInviteError } from "@helpers/api.minmatar.org/corporations";
import Invites from "@/pages/partials/corporation_discord_invites_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/corporation_discord_invites_component/?corporation_id=98000001";

function person(user_id: number, name: string, extra: Record<string, unknown> = {}) {
  return {
    user_id,
    name,
    has_discord: true,
    on_server: false,
    switched_off: false,
    last_invited_at: null,
    last_status: null,
    can_resend_at: null,
    skip_reason: null,
    ...extra,
  };
}

function data(extra: Record<string, unknown> = {}) {
  return {
    state: "ready",
    server_name: "Rattini Discord",
    corporation_name: "Rattini Tribe",
    sender: "Ceo Main, CEO",
    members: 5,
    on_server: 2,
    unregistered: 3,
    list_read_at: "2026-12-20T10:00:00Z",
    note_max_length: 300,
    invite_every_days: 7,
    max_per_send: 200,
    missing: [
      person(11, "Alice"),
      person(12, "Bob", { switched_off: true, skip_reason: "switched_off" }),
    ],
    without_discord: [person(13, "Carol", { has_discord: false, skip_reason: "no_discord" })],
    ...extra,
  };
}

async function render(form?: Record<string, string | string[]>) {
  const container = await AstroContainer.create();
  let body: FormData | undefined;
  if (form) {
    body = new FormData();
    for (const [key, value] of Object.entries(form))
      for (const item of Array.isArray(value) ? value : [value]) body.append(key, item);
  }
  return container.renderToString(Invites, {
    request: new Request(URL, {
      method: form ? "POST" : "GET",
      headers: { cookie: `auth_token=${AUTH_TOKEN}` },
      body,
    }),
  });
}

beforeEach(() => {
  get_invites.mockReset();
  send_invites.mockReset();
  refresh_invites.mockReset();
});

test("lists who is missing, with the counts", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render();

  expect(html).toContain("Invite missing members");
  expect(html).toContain("Rattini Discord");
  expect(html).toContain("Alice");
  expect(html).toContain("Never invited");
  expect(html).toContain("Has these messages switched off");
  expect(html).toContain("Show the 1");
  expect(html).toContain("registered on the site.");
  expect(html).toContain("3 characters");
  expect(html).toContain("Review 1 invites");
});

test("a switched-off pilot can't be ticked", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render();
  const bob = html.slice(html.indexOf('value="12"') - 300, html.indexOf('value="12"') + 300);

  expect(bob).toContain("disabled");
});

test("review shows the names and the exact message, and sends nothing", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "review", user_ids: ["11"], note: "Come say hi." });

  expect(html).toContain("Send 1 invites?");
  expect(html).toContain("Alice get this message");
  expect(html).toContain("Join the Rattini Tribe Discord");
  expect(html).toContain("Ceo Main, CEO invited you");
  expect(html).toContain("Come say hi.");
  expect(send_invites).not.toHaveBeenCalled();
});

test("sending shows each pilot's status", async () => {
  send_invites.mockResolvedValue({ sent: [11], skipped: [], minutes: 1 });
  get_invites.mockResolvedValue(data({
    missing: [person(11, "Alice", { last_status: "waiting", last_invited_at: "2026-12-20T11:00:00Z" })],
  }));
  const html = await render({ action: "send", user_ids: ["11"], note: "" });

  expect(send_invites).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, [11], "");
  expect(html).toContain("After sending");
  expect(html).toContain("about 1 min");
  expect(html).toContain("Waiting");
});

test("a refused send says why and stays on the list", async () => {
  send_invites.mockRejectedValue(new DiscordMemberInviteError("note_mentions"));
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "send", user_ids: ["11"], note: "@everyone" });

  expect(html).toContain("mention people, roles or channels.");
  expect(html).toContain("Review");
});

test("an unreadable server list says so and offers to try again", async () => {
  get_invites.mockResolvedValue(data({ state: "unavailable", missing: [], without_discord: [] }));
  const html = await render();

  expect(html).toContain("Server list unavailable");
  expect(html).toContain("No invites were sent.");
  expect(html).not.toContain("Nobody missing");
});

test("without the bot it only offers to connect it", async () => {
  get_invites.mockResolvedValue(data({ state: "not_connected", missing: [], without_discord: [] }));
  const html = await render();

  expect(html).toContain("Bot not connected");
  expect(html).toContain("discord_bot_connect_init");
});

test("nobody missing", async () => {
  get_invites.mockResolvedValue(data({ missing: [] }));
  const html = await render();

  expect(html).toContain("Nobody missing");
  expect(html).toContain("1 members haven");
});

test("try again queues a fresh read", async () => {
  get_invites.mockResolvedValue(data({ state: "unavailable", missing: [] }));
  const html = await render({ action: "refresh" });

  expect(refresh_invites).toHaveBeenCalledWith(AUTH_TOKEN, 98000001);
  expect(html).toContain("Reading the server again.");
});

test("a pilot without access is refused", async () => {
  get_invites.mockResolvedValue(null);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Invites, {
    request: new Request(URL, { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
  });

  expect(response.status).toBe(403);
});
