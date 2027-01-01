// Bringing a corporation into Associates (#3791): the CEO's screens and the staff dialog.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { boreal, owned_structures, quiet_harbour, ready_checks, waiting_request } from "../../../rust/fixtures/features/associates";

const viewer = vi.hoisted(() => ({ token: "token" as string | false }));
const api = vi.hoisted(() => ({
  get_led_corporations: vi.fn(), get_associate_checks: vi.fn(), start_associate_request: vi.fn(),
  get_associate_request: vi.fn(), post_associate_action: vi.fn(),
}));
vi.mock("@helpers/request_user", () => ({ get_request_user: () => ({ auth_token: viewer.token, user: viewer.token ? { user_id: 1 } : false }) }));
vi.mock("@helpers/api.minmatar.org/associates", () => api);

import Accept from "../../../src/pages/partials/associate_accept_component.astro";
import Join from "../../../src/pages/partials/associate_request_component.astro";

const call = async (component: any, query: string, init: RequestInit = {}) => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(component, {
    request: new Request(`http://localhost/partials/x/${query}`, { ...init, headers: { "HX-Request": "true" } }),
  });
  return { response, html: await response.text() };
};
const join = (query = "") => call(Join, query);
const press = (query: string) => call(Join, query, { method: "POST" });
const conflict = (message: string) => new Error(message, { cause: 409 });

beforeEach(() => {
  viewer.token = "token";
  Object.values(api).forEach((mock) => mock.mockReset());
  api.get_led_corporations.mockResolvedValue([boreal]);
  api.get_associate_checks.mockResolvedValue(ready_checks);
});

describe("the CEO's screens", () => {
  it("are refused signed out", async () => {
    viewer.token = false;
    expect((await join()).response.status).toBe(403);
  });

  it("ask for the CEO when none is on the account, and come back to the page", async () => {
    api.get_led_corporations.mockResolvedValue([]);
    const { html } = await join();
    expect(html).toContain("Log in with EVE as its CEO.");
    expect(html).toContain("/redirects/add_ceo_token_init?redirect=%2Falliance%2Fcorporations%2Fassociates%2Fbring%2F");
  });

  it("go straight to the steps with one corporation, and ask which with two", async () => {
    expect((await join()).html).toContain("Two things to do in EVE");

    api.get_led_corporations.mockResolvedValue([boreal, quiet_harbour]);
    const { html } = await join();
    expect(html).toContain("Which corporation?");
    expect(html).toContain("?corporation=98003792");
    expect((await join("?corporation=98003792")).html).toContain("Two things to do in EVE");
    expect(api.get_associate_checks).toHaveBeenLastCalledWith("token", 98003792);
  });

  it("ask about structures the site couldn't list", async () => {
    api.get_associate_checks.mockResolvedValue({ ...ready_checks, structures_checked: false });
    const { html } = await join();
    expect(html).toContain("Three things to do in EVE");
    expect(html).toContain("I’ve done all three");
  });

  it("name what is in the way, with no way past it", async () => {
    api.get_associate_checks.mockResolvedValue({ ...ready_checks, ready: false, structures: owned_structures });
    let html = (await join()).html;
    expect(html).toContain("Boreal Foundry still owns 6 structures");
    expect(html).toContain("Show all 6");
    expect(html).not.toContain("action=start");

    // The alliance comes first: leaving it is a day's wait.
    api.get_associate_checks.mockResolvedValue({ ...ready_checks, ready: false, alliance_id: 5, alliance_name: "Cobalt Concord", structures: owned_structures });
    html = (await join()).html;
    expect(html).toContain("Boreal Foundry is in Cobalt Concord. Quit it in EVE.");
    expect(html).not.toContain("still owns");
    expect(html).not.toContain("action=start");
  });

  it("start a request, then look for its ticket until there is one", async () => {
    api.start_associate_request.mockResolvedValue({ ...waiting_request, ticket_url: "" });
    let html = (await press("?corporation=98003791&action=start")).html;
    expect(api.start_associate_request).toHaveBeenCalledWith("token", 98003791);
    expect(html).toContain("Opening your help ticket");
    expect(html).toMatch(/request=1&(amp;|#38;)?tries=1/);

    api.get_associate_request.mockResolvedValue({ ...waiting_request, ticket_url: "" });
    html = (await join("?request=1&tries=10")).html;
    expect(html).toContain("Discord is slow.");
    expect(html).not.toContain("load delay");

    api.get_associate_request.mockResolvedValue(waiting_request);
    html = (await join("?request=1&tries=2")).html;
    expect(html).toContain("Your help ticket is open");
    expect(html).toContain(waiting_request.ticket_url);
  });

  it("say what changed when a start is refused", async () => {
    api.start_associate_request.mockRejectedValue(conflict("It still owns structures."));
    api.get_associate_checks.mockResolvedValue({ ...ready_checks, ready: false, structures: owned_structures.slice(0, 1) });
    let html = (await press("?corporation=98003791&action=start")).html;
    expect(html).toContain("Boreal Foundry still owns 1 structure");
    expect(html).not.toContain("It still owns structures.");

    // Nothing on the screen explains it, so the reason shows.
    api.start_associate_request.mockRejectedValue(conflict("Someone else is already bringing it."));
    api.get_associate_checks.mockResolvedValue(ready_checks);
    html = (await press("?corporation=98003791&action=start")).html;
    expect(html).toContain("Someone else is already bringing it.");
    expect(html).toContain("Two things to do in EVE");
  });

  it("show an open request instead of the steps, and only what needs fixing", async () => {
    const fixing = { ...waiting_request, status: "fixing", fix_reason: "transfers_on" };
    api.get_led_corporations.mockResolvedValue([{ ...boreal, request: fixing }]);
    let html = (await join()).html;
    expect(html).toContain("Boreal Foundry still accepts structure transfers.");
    expect(html).toContain("Turn off structure transfers");
    expect(html).not.toContain("Apply to Associates");
    expect(api.get_associate_checks).not.toHaveBeenCalled();

    const other = { ...fixing, fix_reason: "other", fix_note: "Rename <b>it</b> first" };
    api.get_led_corporations.mockResolvedValue([{ ...boreal, request: other }]);
    html = (await join()).html;
    expect(html).toContain("Rename &lt;b&gt;it&lt;/b&gt; first");
  });

  it("save fixed, and go back to the list after withdrawing", async () => {
    api.post_associate_action.mockResolvedValue(waiting_request);
    expect((await press("?request=1&action=fixed")).html).toContain("Your help ticket is open");
    const { response } = await press("?request=1&action=withdraw");
    expect(api.post_associate_action).toHaveBeenLastCalledWith("token", 1, { action: "withdraw", note: "" });
    expect(response.headers.get("HX-Redirect")).toBe("/alliance/corporations/associates/");
    expect(response.headers.get("HX-Trigger")).toContain("Request withdrawn");
  });

  it("start over from a request that was withdrawn", async () => {
    api.get_associate_request.mockResolvedValue({ ...waiting_request, status: "withdrawn" });
    expect((await join("?request=1")).html).toContain("Two things to do in EVE");
  });

  it("offer another try when EVE doesn't answer", async () => {
    api.get_led_corporations.mockRejectedValue(new Error("EVE isn't answering. Try again.", { cause: 503 }));
    const { html } = await join("?corporation=98003791");
    expect(html).toContain("answering. Try again.");
    expect(html).toContain("Check again");
  });
});

describe("the staff dialog", () => {
  const post = (query: string, fields: Record<string, string> = {}) =>
    call(Accept, query, { method: "POST", body: new URLSearchParams(fields) });

  it("says what to press in EVE, or what the CEO has to fix", async () => {
    api.get_associate_request.mockResolvedValue(waiting_request);
    expect((await call(Accept, "?request=1")).html).toContain("Right-click Boreal Foundry, then View and Accept.");
    expect((await call(Accept, "?request=1&view=fix")).html).toContain("What does Arda Vell need to fix?");
  });

  it("offers nothing once someone else dealt with it", async () => {
    api.get_associate_request.mockResolvedValue({ ...waiting_request, status: "accepted" });
    const { html } = await call(Accept, "?request=1");
    expect(html).toContain("Someone already dealt with this one.");
    expect(html).not.toContain("Accepted in EVE");
  });

  it("closes and refreshes the tasks when it is saved", async () => {
    api.post_associate_action.mockResolvedValue({ ...waiting_request, status: "accepted" });
    const { response } = await post("?request=1&action=accept");
    expect(response.headers.get("HX-Trigger")).toContain("associate-decided");
    expect(response.headers.get("HX-Trigger")).toContain("tasks-changed");
    expect(response.headers.get("HX-Trigger")).toContain("Boreal Foundry accepted");
  });

  it("sends the note only with Something else", async () => {
    api.post_associate_action.mockResolvedValue(waiting_request);
    await post("?request=1&action=send_back", { reason: "transfers_on", note: "typed, then changed my mind" });
    expect(api.post_associate_action).toHaveBeenLastCalledWith("token", 1, { action: "send_back", reason: "transfers_on", note: "" });
    await post("?request=1&action=send_back", { reason: "other", note: " Rename it " });
    expect(api.post_associate_action).toHaveBeenLastCalledWith("token", 1, { action: "send_back", reason: "other", note: "Rename it" });
  });

  it("stays open and says why when it isn't saved", async () => {
    api.post_associate_action.mockRejectedValue(conflict("Say what to fix."));
    const { response, html } = await post("?request=1&action=send_back", { reason: "other", note: "" });
    expect(html).toContain("Say what to fix.");
    expect(response.headers.get("HX-Trigger")).toBeNull();
  });

  it("does only the two things staff can do", async () => {
    expect((await post("?request=1&action=withdraw")).response.status).toBe(403);
    expect(api.post_associate_action).not.toHaveBeenCalled();
  });
});
