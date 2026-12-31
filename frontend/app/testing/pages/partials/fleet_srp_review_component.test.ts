// The SRP team's list on a fleet, and who can decide a claim (#3788).
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, it, vi } from "vitest";

import { claims } from "../../../rust/fixtures/features/srp_claims";

const viewer = vi.hoisted(() => ({ processes: false }));
vi.mock("@helpers/request_user", () => ({ get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }) }));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
  can: (_: unknown, gate: string) => gate === "srp.process" && viewer.processes,
  can_custom: async () => true,
}));
vi.mock("@helpers/api.minmatar.org/srp", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/srp")>()),
  get_fleet_srp_review: vi.fn(),
  update_fleet_srp: vi.fn(),
}));

import Partial from "../../../src/pages/partials/fleet_srp_review_component.astro";
import { get_fleet_srp_review, update_fleet_srp } from "@helpers/api.minmatar.org/srp";

const render = async (query: string, init?: RequestInit) => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Partial, {
    request: new Request(`http://localhost/partials/fleet_srp_review_component/?fleet_id=3788${query}`, init),
  });
  return { response, html: await response.text() };
};
const decide = (status: string, reason = "") =>
  render(`&reimbursement_id=1&status=${status}`, { method: "PATCH", body: new URLSearchParams({ reason }) });

beforeEach(() => {
  viewer.processes = false;
  vi.mocked(get_fleet_srp_review).mockResolvedValue({ can_review_fleet: true, items: claims } as never);
  vi.mocked(update_fleet_srp).mockReset().mockResolvedValue({ database_update_status: "Success", evemail_status: "Success" } as never);
});

it("adds up what waits, and marks fits that differ", async () => {
  const { html } = await render("");
  expect(html).toContain("2 claims, 625M\u00a0ISK");
  expect(html).toContain("Guardian · Different fit");
  expect(html).toContain("Guardian · Different fit · Rejected");
});

it("gives the SRP team Approve and Reject", async () => {
  viewer.processes = true;
  const { html } = await render("&reimbursement_id=1");
  for (const text of ["Rens Alt's Guardian", "Their fit", "Fell before reps landed.", "/intel/combatlog/7", "Pay Rens Runner", "Approve 300M\u00a0ISK"])
    expect(html.replaceAll("&#39;", "'")).toContain(text);
  expect(html).toContain('minlength="10"');
});

it("gives an FC Reject only", async () => {
  const { html } = await render("&reimbursement_id=1");
  expect(html).not.toContain("Approve");
  expect(html).not.toContain("Pay Rens Runner");
  expect(html).toContain("status=rejected");
});

it("never approves for an FC who asks for it", async () => {
  await decide("approved", "A long enough reason");
  expect(update_fleet_srp).toHaveBeenCalledWith("token", "rejected", 1, "A long enough reason");
});

it("approves for the SRP team and closes the dialog", async () => {
  viewer.processes = true;
  const { response } = await decide("approved");
  expect(update_fleet_srp).toHaveBeenCalledWith("token", "approved", 1, undefined);
  expect(response.headers.get("HX-Trigger")).toBe("srp-decided");
});

it.each([["Error sending mail: ESI 520", true], ["Queued", false]])("warns about a decision mail that is %s: %s", async (evemail_status, warns) => {
  viewer.processes = true;
  vi.mocked(update_fleet_srp).mockResolvedValue({ database_update_status: "Success", evemail_status } as never);
  const { html } = await decide("approved");
  expect(html.includes("the EVE mail to the pilot failed")).toBe(warns);
});

it("keeps the dialog open and says so when the decision isn't saved", async () => {
  vi.mocked(update_fleet_srp).mockRejectedValue(new Error("Already paid"));
  const { response, html } = await decide("rejected", "A long enough reason");
  expect(response.headers.get("HX-Trigger")).toBeNull();
  expect(html).toContain("Already paid");
});

it("says the claim is gone when the pilot withdrew it meanwhile", async () => {
  expect((await render("&reimbursement_id=99")).html).toContain("This claim is gone.");
});

it("leaves only Reject's history on a claim the pilot submitted again", async () => {
  viewer.processes = true;
  const [first] = claims;
  vi.mocked(get_fleet_srp_review).mockResolvedValue({
    can_review_fleet: true,
    items: [{ ...first, id: 9 }, { ...first, status: "rejected", denial_reason: "Wrong refit." }],
  } as never);
  expect((await render("&reimbursement_id=1")).html).not.toContain("Approve");
  expect((await render("&reimbursement_id=9")).html).toContain("Approve 300M\u00a0ISK");
});

it("keeps the name and amount to copy after approving", async () => {
  viewer.processes = true;
  vi.mocked(get_fleet_srp_review).mockResolvedValue({ can_review_fleet: true, items: [{ ...claims[0], status: "approved" }] } as never);
  const { html } = await render("&reimbursement_id=1");
  expect(html).toContain("Pay Rens Runner");
  expect(html).not.toContain("Approve 300M\u00a0ISK");
});
