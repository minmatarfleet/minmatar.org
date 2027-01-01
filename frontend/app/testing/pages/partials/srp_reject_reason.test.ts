// Owner decision 2026-12-07 (#3470, FLT-9 follow-up): a reviewer must give
// a reason to reject an SRP claim, and the reason goes in the pilot's mail.
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { beforeEach, expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/gates", async (original) => ({
  ...(await original<typeof import("@helpers/gates")>()),
  get_gates: async () => ({}),
  can: () => false,
}));
vi.mock("@helpers/api.minmatar.org/srp", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/srp")>()),
  update_fleet_srp: vi.fn(),
  set_srp_paid: vi.fn(),
  get_srp_stats: vi.fn(async () => null),
}));
// The table re-render isn't under test: fail it fast.
vi.mock("@helpers/fetching/srp", () => ({
  fetch_fleet_srps: () => Promise.reject(new Error("not under test")),
}));

import Partial from "../../../src/pages/partials/srp_table_component.astro";
import SRPItem from "../../../src/components/blocks/SRPItem.astro";
import { set_srp_paid, update_fleet_srp } from "@helpers/api.minmatar.org/srp";

const reject = async (reason: string | null) => {
  const container = await AstroContainer.create();
  const body = new URLSearchParams();
  if (reason !== null) body.set("reason", reason);
  const response = await container.renderToResponse(Partial, {
    request: new Request(
      "http://localhost/partials/srp_table_component/?fleet_id=0&reimbursement_id=5&status=rejected",
      {
        method: "PATCH",
        body,
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      },
    ),
  });
  return response.headers.get("HX-Trigger");
};

beforeEach(() => {
  vi.mocked(update_fleet_srp).mockReset();
  vi.mocked(update_fleet_srp).mockResolvedValue({
    database_update_status: "Success",
    evemail_status: "Success",
  });
});

test("a rejection without a reason is not sent", async () => {
  const said = await reject("   ");
  expect(update_fleet_srp).not.toHaveBeenCalled();
  expect(said).toContain("Enter a reason to reject this request.");
});

test("a rejection sends its reason to the API", async () => {
  await reject("Not a doctrine fit");
  expect(update_fleet_srp).toHaveBeenCalledWith("token", "rejected", 5, "Not a doctrine fit");
});

const claim = {
  id: 42,
  fleet_id: 7,
  character_id: 1,
  character_name: "Pilot",
  primary_character_id: 1,
  primary_character_name: "Pilot",
  ship_type_id: 587,
  ship_name: "Rifter",
  killmail_id: 9,
  amount: 1000000,
  category: "dps",
  combat_log_id: 0,
  status: "pending",
};
const item = async (props: object) =>
  (await AstroContainer.create()).renderToString(SRPItem, {
    props: { srp: claim, readonly: false, filterable: false, ...props } as never,
  });

test("the SRP dialog has a reason field the reject button sends", async () => {
  const html = await item({});
  expect(html).toContain('id="srp-reject-reason-42"');
  expect(html).toContain('name="reason"');
  expect(html).toContain('hx-include="#srp-reject-reason-42"');
  expect(html).toContain('x-bind:disabled="!reject_reason.trim()"');
});

// #4222: two people could both pay the same loss.
test("the queue marks a claim paid, and then shows who did", async () => {
  expect(await item({})).toContain("paid=true");
  const html = await item({ srp: { ...claim, paid_at: "2026-12-21T10:05:00Z", paid_by_name: "Brin Oko" } });
  expect(html).toContain("Paid by Brin Oko, 21 Dec");
  expect(html).toContain("paid=false");
  // A paid claim can't be rejected, but it still needs approving.
  expect(html).not.toContain("status=rejected");
  expect(html).toContain("status=approved");
});

test("a pilot can't remove a claim that is paid", async () => {
  expect(await item({ readonly: true })).toContain("show_cancel_srp_dialog");
  expect(await item({ readonly: true, srp: { ...claim, paid_at: "2026-12-21T10:05:00Z" } })).not.toContain("show_cancel_srp_dialog");
});

test("marking paid in the queue sends no decision, and says who got there first", async () => {
  vi.mocked(set_srp_paid).mockRejectedValue(new Error("Already paid by Brin Oko", { cause: 409 }));
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Partial, {
    request: new Request("http://localhost/partials/srp_table_component/?fleet_id=0&reimbursement_id=5&paid=true", { method: "PATCH" }),
  });
  expect(response.headers.get("HX-Trigger")).toContain("The payment wasn't saved. Already paid by Brin Oko");
  expect(set_srp_paid).toHaveBeenCalledWith("token", 5, true);
  expect(update_fleet_srp).not.toHaveBeenCalled();
});
