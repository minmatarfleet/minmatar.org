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

let toast: unknown;
async function render(form?: Record<string, string | string[]>) {
  const container = await AstroContainer.create();
  let body: FormData | undefined;
  if (form) {
    body = new FormData();
    for (const [key, value] of Object.entries(form))
      for (const item of Array.isArray(value) ? value : [value]) body.append(key, item);
  }
  const response = await container.renderToResponse(Invites, {
    request: new Request(URL, {
      method: form ? "POST" : "GET",
      headers: { cookie: `auth_token=${AUTH_TOKEN}` },
      body,
    }),
  });
  toast = JSON.parse(response.headers.get("HX-Trigger") ?? "{}")["toast:show"];
  return response.text();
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

test("the list shows how old the server read is", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render();
  expect(html).toContain("Server list read");
})

test("the limits in the messages come from the API, not the copy", async () => {
  send_invites.mockRejectedValue(new DiscordMemberInviteError("too_many"));
  get_invites.mockResolvedValue(data({ max_per_send: 50, note_max_length: 120 }));
  expect(await render({ action: "send", user_ids: ["11"], note: "" })).toContain("Invite at most 50 pilots");

  send_invites.mockRejectedValue(new DiscordMemberInviteError("note_too_long"));
  get_invites.mockResolvedValue(data({ max_per_send: 50, note_max_length: 120 }));
  expect(await render({ action: "send", user_ids: ["11"], note: "x" })).toContain("Keep the note to 120 characters");
});

test("a usable list can be read again, not only an unavailable one", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render();
  expect(html).toContain("Read again");
  expect(html).toContain('value="refresh"');
});

test("a pilot whose invite was skipped is not told their DMs are closed", async () => {
  get_invites.mockResolvedValue(data({ missing: [person(11, "Alice", { last_invited_at: "2026-12-20T09:00:00Z", last_status: "skipped" })] }));
  const html = await render();
  expect(html).toContain("not sent");
  expect(html).not.toContain("DMs closed");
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
  expect(toast).toEqual({ text: "1 invite on its way" });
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
  refresh_invites.mockResolvedValue(true);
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

test("an invite that failed today says so after Check status", async () => {
  get_invites.mockResolvedValue(data({
    missing: [person(11, "Alice", { skip_reason: "invited_recently", last_status: "failed", last_invited_at: new Date().toISOString(), can_resend_at: new Date(Date.now() + 7 * 86400000).toISOString() })],
  }));
  const html = await render();

  expect(html).toContain("couldn&#39;t deliver. Can re-send in 7 days");
});

test("no more than one send's worth of pilots is ticked", async () => {
  get_invites.mockResolvedValue(data({ max_per_send: 2, missing: [person(11, "Alice"), person(14, "Dan"), person(15, "Erin")] }));
  const html = await render();

  expect(html.match(/<input[^>]*\schecked[\s=>]/g)).toHaveLength(2);
  expect(html).toContain("Review 2 invites");
  expect(html).toContain("2 can be invited at a time");
});

test("review refuses more pilots than one send takes", async () => {
  get_invites.mockResolvedValue(data({ max_per_send: 1, missing: [person(11, "Alice"), person(14, "Dan")] }));
  const html = await render({ action: "review", user_ids: ["11", "14"], note: "" });

  expect(html).toContain("Invite at most 1 pilots");
  expect(html).not.toContain("Send 2 invites?");
});

test("reading again inside the cooldown says when, and doesn't claim to be reading", async () => {
  refresh_invites.mockResolvedValue(false);
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "refresh" });

  expect(html).toContain("can be read again within 5 minutes");
  expect(html).not.toContain("Reading the server again.");
});

test("trying again inside the cooldown says when on the unavailable screen", async () => {
  refresh_invites.mockResolvedValue(false);
  get_invites.mockResolvedValue(data({ state: "unavailable", missing: [] }));
  const html = await render({ action: "refresh" });

  expect(html).toContain("can be read again within 5 minutes");
});

// Break-it tests

test("a name with markup is escaped", async () => {
  get_invites.mockResolvedValue(data({
    missing: [person(11, '<script>alert(1)</script>')],
  }));
  const html = await render();

  expect(html).not.toContain("<script>alert(1)</script>");
});

test("a note with markup is escaped on the review step", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "review", user_ids: ["11"], note: '<img src=x onerror=alert(1)>' });

  expect(html).toContain("<blockquote");
  expect(html).toContain("&lt;img src=x onerror=alert(1)&gt;");
});

test("review with nobody ticked does not offer to send", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "review", note: "" });

  expect(send_invites).not.toHaveBeenCalled();
  expect(html).not.toContain("Send 0 invites?");
});

test("send with nobody ticked sends nothing", async () => {
  get_invites.mockResolvedValue(data());
  await render({ action: "send", note: "" });

  // The server answers nobody_picked; the page may ask, but never with anyone.
  for (const call of send_invites.mock.calls) expect(call[2]).toEqual([]);
});

test("a ticked pilot who is not in the list is not reviewed", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "review", user_ids: ["999"], note: "" });

  expect(html).not.toContain("Send 1 invites?");
});

test("review never ticks a switched-off or no-Discord pilot", async () => {
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "review", user_ids: ["12", "13"], note: "" });

  expect(html).not.toContain("Send 2 invites?");
  expect(send_invites).not.toHaveBeenCalled();
});

test("a duplicated user id sends once", async () => {
  send_invites.mockResolvedValue({ sent: [11], skipped: [], minutes: 1 });
  get_invites.mockResolvedValue(data());
  await render({ action: "send", user_ids: ["11", "11"], note: "" });

  expect(send_invites).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, [11], "");
});

test("an unknown action sends nothing", async () => {
  get_invites.mockResolvedValue(data());
  await render({ action: "delete_everything", user_ids: ["11"], note: "" });

  expect(send_invites).not.toHaveBeenCalled();
  expect(refresh_invites).not.toHaveBeenCalled();
});

test("the note is trimmed before sending", async () => {
  send_invites.mockResolvedValue({ sent: [11], skipped: [], minutes: 1 });
  get_invites.mockResolvedValue(data());
  await render({ action: "send", user_ids: ["11"], note: "   hi   " });

  expect(send_invites).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, [11], "hi");
});

test("a too-long note is refused with its message and the list stays", async () => {
  send_invites.mockRejectedValue(new DiscordMemberInviteError("note_too_long"));
  get_invites.mockResolvedValue(data());
  const html = await render({ action: "send", user_ids: ["11"], note: "x".repeat(301) });

  expect(html).toContain("Alice");
  expect(html).not.toContain("After sending");
});

test("an unavailable list on send says so and shows no pilots to tick", async () => {
  send_invites.mockRejectedValue(new DiscordMemberInviteError("unavailable"));
  get_invites.mockResolvedValue(data({ state: "unavailable", missing: [], without_discord: [] }));
  const html = await render({ action: "send", user_ids: ["11"], note: "" });

  expect(html).toContain("Server list unavailable");
  expect(html).not.toContain('value="11"');
});

test("unavailable never reads as nobody missing, even with members counted", async () => {
  get_invites.mockResolvedValue(data({ state: "unavailable", missing: [], without_discord: [], on_server: 0 }));
  const html = await render();

  expect(html).not.toContain("Nobody missing");
});

test("skipped pilots after a send are listed with a reason", async () => {
  send_invites.mockResolvedValue({
    sent: [],
    skipped: [{ user_id: 11, reason: "invited_recently" }],
    minutes: 1,
  });
  get_invites.mockResolvedValue(data({
    missing: [person(11, "Alice", { skip_reason: "invited_recently", last_invited_at: "2026-12-20T11:00:00Z", last_status: "waiting" })],
  }));
  const html = await render({ action: "send", user_ids: ["11"], note: "" });

  expect(html).toContain("1 weren&#39;t sent");
  expect(html).not.toContain("Nobody missing");
});

test("a failed fetch of the list (null) refuses rather than crashing", async () => {
  get_invites.mockResolvedValue(null);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Invites, {
    request: new Request(URL, {
      method: "POST",
      headers: { cookie: `auth_token=${AUTH_TOKEN}` },
      body: (() => { const f = new FormData(); f.set("action", "send"); f.append("user_ids", "11"); return f; })(),
    }),
  });

  expect(response.status).toBe(403);
});

test("signed out with no cookie sends nothing", async () => {
  get_invites.mockResolvedValue(null);
  const container = await AstroContainer.create();
  const body = new FormData();
  body.set("action", "send");
  body.append("user_ids", "11");
  await container.renderToResponse(Invites, { request: new Request(URL, { method: "POST", body }) });

  expect(send_invites).not.toHaveBeenCalled();
});
