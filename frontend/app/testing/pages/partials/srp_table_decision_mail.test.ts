// A reviewer's SRP decision saves even when the pilot's EVE mail fails; the
// table then says the pilot wasn't told (#3450, FLT-9).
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
import { update_fleet_srp } from "@helpers/api.minmatar.org/srp";

const patch = async () => {
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(Partial, {
    request: new Request(
      "http://localhost/partials/srp_table_component/?fleet_id=0&reimbursement_id=5&status=approved",
      { method: "PATCH", body: new URLSearchParams({ pilot: "Runa Sted" }) },
    ),
  });
  return JSON.parse(response.headers.get("HX-Trigger") ?? "{}")["toast:show"];
};

beforeEach(() => {
  vi.mocked(update_fleet_srp).mockReset();
});

test("a failed decision mail warns the reviewer", async () => {
  vi.mocked(update_fleet_srp).mockResolvedValue({
    database_update_status: "Success",
    evemail_status: "Error sending mail: ESI 520",
  });
  expect(await patch()).toEqual({ text: "Claim approved, but Runa Sted wasn't told. Write to them yourself", tone: "failed" });
});

const no_warning = async (evemail_status: string) => {
  vi.mocked(update_fleet_srp).mockResolvedValue({ database_update_status: "Success", evemail_status });
  expect(await patch()).toEqual({ text: "Claim approved" });
};

test("a sent decision mail shows no warning", () => no_warning("Success"));

test("a decision mail queued for later shows no warning", () => no_warning("Queued"));

test("a decision that isn't saved offers Try again, or says why", async () => {
  vi.mocked(update_fleet_srp).mockRejectedValue(new Error("fetch failed"));
  expect(await patch()).toEqual({ text: "The claim wasn't approved", tone: "failed", action: { label: "Try again", repeat: true } });
  vi.mocked(update_fleet_srp).mockRejectedValue(new Error("It is already paid", { cause: 409 }));
  expect(await patch()).toEqual({ text: "The claim wasn't approved. It is already paid", tone: "failed" });
});
