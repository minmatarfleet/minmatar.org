// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";
import * as jose from "jose";

const get_rules = vi.fn();
const save_rule = vi.fn();
const remove_rule = vi.fn();
const save_pause = vi.fn();
vi.mock("@helpers/api.minmatar.org/corporations", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/corporations")>()),
  get_corporation_forwarding_rules: (...args: unknown[]) => get_rules(...args),
  save_corporation_forwarding_rule: (...args: unknown[]) => save_rule(...args),
  remove_corporation_forwarding_rule: (...args: unknown[]) => remove_rule(...args),
  save_corporation_channel_pause: (...args: unknown[]) => save_pause(...args),
}));

import { FleetFollowError } from "@helpers/api.minmatar.org/corporations";
import Rules from "@/pages/partials/corporation_forwarding_rules_component.astro";

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: "ceo" }).encode();
const URL = "http://localhost:4321/partials/corporation_forwarding_rules_component/?corporation_id=98000001";

const EMPTY = {
  bot_ready: true,
  channels: [{ id: "1", name: "schedule" }, { id: "2", name: "pings" }],
  rules: [],
  pause_exposed: false,
  exposure_checked_at: null,
  exposure_check_failed: false,
};
const SCHEDULE = {
  event: "fleet_schedule",
  channel_id: "1",
  channel_name: "schedule",
  own_fleets_only: false,
  warnings: [],
  last_posted_at: null,
  last_error: "",
  exposed: [],
  paused_reason: "",
};

let toast: unknown;
async function render(form?: Record<string, string>) {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Rules, {
    request: new Request(URL, {
      method: form ? "POST" : "GET",
      headers: { cookie: `auth_token=${AUTH_TOKEN}` },
      body: form ? new URLSearchParams(form) : undefined,
    }),
  });
  toast = JSON.parse(response.headers.get("HX-Trigger") ?? "{}")["toast:show"];
  return response.text();
}

beforeEach(() => {
  for (const mock of [get_rules, save_rule, remove_rule, save_pause]) mock.mockReset();
  get_rules.mockResolvedValue(EMPTY);
});

test("offers a channel for the schedule and for start pings", async () => {
  const html = await render();

  expect(html).toContain("Fleet schedule");
  expect(html).toContain("Fleet pings");
  expect(html).toContain("#pings");
  expect(html).not.toContain("Pause when");
});

test("saving a picked channel registers it", async () => {
  save_rule.mockResolvedValue({ ...EMPTY, rules: [SCHEDULE] });

  const html = await render({ action: "save", event: "fleet_schedule", channel_id: "1", own_fleets_only: "on" });

  expect(save_rule).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, "fleet_schedule", { channel_id: "1", own_fleets_only: true });
  expect(toast).toEqual({ text: "Channels saved" });
  expect(html).not.toContain("Channels saved");
});

test("saving with no channel stops posting", async () => {
  remove_rule.mockResolvedValue(EMPTY);

  await render({ action: "save", event: "fleet_ping", channel_id: "" });

  expect(remove_rule).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, "fleet_ping");
  expect(save_rule).not.toHaveBeenCalled();
});

test("names who can see a channel and shouldn't, and that it is paused", async () => {
  get_rules.mockResolvedValue({
    ...EMPTY,
    pause_exposed: true,
    rules: [{ ...SCHEDULE, exposed: [{ username: "stranger", reason: "not_linked" }], paused_reason: "exposed" }],
  });

  const html = await render();

  expect(html).toContain("@stranger");
  expect(html).toContain("Posting is paused");
  expect(html).toContain("Pause when");
});

test("a failed check says so", async () => {
  get_rules.mockResolvedValue({ ...EMPTY, rules: [SCHEDULE], exposure_check_failed: true });

  expect(await render()).toContain("check who can see");
});

test("changing the pause setting saves it", async () => {
  save_pause.mockResolvedValue(EMPTY);

  await render({ action: "pause", pause_exposed: "on" });

  expect(save_pause).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, { pause_exposed: true });
});

test("keeps the current channel in the list when Discord doesn't answer", async () => {
  get_rules.mockResolvedValue({ ...EMPTY, channels: [], rules: [SCHEDULE] });

  expect(await render()).toContain("#schedule");
});

test("names the first ten who can see a channel and counts the rest", async () => {
  const exposed = Array.from({ length: 25 }, (_, n) => ({ username: `viewer${n}`, reason: "not_linked" }));
  get_rules.mockResolvedValue({ ...EMPTY, rules: [{ ...SCHEDULE, exposed }] });

  const html = await render();

  expect(html).toContain("@viewer9 ");
  expect(html).not.toContain("@viewer10 ");
  expect(html).toContain("and 15 more");
});

test("says so when channels are set but the bot isn't connected", async () => {
  get_rules.mockResolvedValue({ ...EMPTY, bot_ready: false, rules: [SCHEDULE] });

  const html = await render();

  expect(html).toContain("bot isn&#39;t connected");
  expect(html).not.toContain("Save schedule channel");
});

test("shows nothing while the bot isn't connected and nothing is set", async () => {
  get_rules.mockResolvedValue({ ...EMPTY, bot_ready: false });

  const html = await render();

  expect(html).not.toContain("bot isn&#39;t connected");
  expect(html).not.toContain("Fleet schedule");
});

test("a save that fails because the bot was disconnected says so", async () => {
  save_rule.mockRejectedValue(new FleetFollowError("unknown_event"));
  get_rules.mockResolvedValue({ ...EMPTY, bot_ready: false, channels: [] });

  const html = await render({ action: "save", event: "fleet_schedule", channel_id: "1" });

  expect(html).toContain('role="alert"');
});
