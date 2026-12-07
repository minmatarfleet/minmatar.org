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
  get_srp_stats: vi.fn(async () => null),
}));
// The table re-render isn't under test: fail it fast.
vi.mock("@helpers/fetching/srp", () => ({
  fetch_fleet_srps: () => Promise.reject(new Error("not under test")),
}));

import Partial from "../../../src/pages/partials/srp_table_component.astro";
import SRPItem from "../../../src/components/blocks/SRPItem.astro";
import { update_fleet_srp } from "@helpers/api.minmatar.org/srp";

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
  return response.text();
};

beforeEach(() => {
  vi.mocked(update_fleet_srp).mockReset();
  vi.mocked(update_fleet_srp).mockResolvedValue({
    database_update_status: "Success",
    evemail_status: "Success",
  });
});

test("a rejection without a reason is not sent", async () => {
  const html = await reject("   ");
  expect(update_fleet_srp).not.toHaveBeenCalled();
  expect(html).toContain("Enter a reason to reject this request.");
});

test("a rejection sends its reason to the API", async () => {
  await reject("Not a doctrine fit");
  expect(update_fleet_srp).toHaveBeenCalledWith("token", "rejected", 5, "Not a doctrine fit");
});

test("the SRP dialog has a reason field the reject button sends", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(SRPItem, {
    props: {
      srp: {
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
      },
      readonly: false,
      filterable: false,
    },
  });
  expect(html).toContain('id="srp-reject-reason-42"');
  expect(html).toContain('name="reason"');
  expect(html).toContain('hx-include="#srp-reject-reason-42"');
  expect(html).toContain('x-bind:disabled="!reject_reason.trim()"');
});
