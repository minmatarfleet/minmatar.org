// What the SRP claim screens say (#3788).
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'

import { i18n } from "@helpers/i18n";
import {
  claim_blocked, claim_error, claim_url, expires_text, fit_text, loss_text, lost_title, module_pairs,
} from "@helpers/srp_claim";
import {
  every_answer, guardian_claim, guardian_killmail, guardian_loss, one_module_different,
} from "../../rust/fixtures/features/srp_claims";

const api = vi.hoisted(() => ({ get_srp_losses: vi.fn(), get_fleet_srp: vi.fn() }));
vi.mock("@helpers/api.minmatar.org/srp", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/srp")>()),
  ...api,
}));
import { fetch_my_losses } from "@helpers/fetching/srp";

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL("http://localhost/"));
const NOW = Date.parse("2026-12-22T12:00:00Z");
const after = (hours: number) => new Date(NOW + hours * 3_600_000).toISOString();

describe("expires_text", () => {
  it.each([
    [7 * 24, "Expires in 7 days."],
    [6 * 24 + 1, "Expires in 7 days."],
    [25, "Expires in 2 days."],
    [24, "Expires in 24 hours."],
    [1.5, "Expires in 2 hours."],
    [0.2, "Expires in 1 hour."],
    [0, "Not submitted in time."],
    [-5, "Not submitted in time."],
  ])("%d hours left: %s", (hours, text) => {
    expect(expires_text(t, after(hours), NOW)).toBe(text);
  });
});

it("says what became of each loss", () => {
  expect(every_answer.slice(0, 5).map((loss) => loss_text(t, "en", loss))).toEqual([
    "The SRP team has it.",
    "Paid Mon 21 Dec.",
    "Rejected: Not in the fleet when it died.",
    "Not submitted in time.",
    "SRP doesn't cover it.",
  ]);
  // A reviewer's own words go in as they are, "$&" included.
  expect(loss_text(t, "en", { ...every_answer[2], reason: "Lost $& twice" })).toBe("Rejected: Lost $& twice");
  expect(loss_text(t, "en", { ...guardian_loss, fleet_objective: "Defend the ihub." })).toMatch(/^Defend the ihub\. Expires/);
});

it("uses an before a vowel", () => {
  expect(lost_title(t, "Guardian")).toBe("You lost a Guardian");
  expect(lost_title(t, "Eagle")).toBe("You lost an Eagle");
});

describe("the fit check", () => {
  it("counts modules, not rows", () => {
    const [module] = one_module_different.missing;
    expect(fit_text(t, one_module_different, "Guardian")).toBe("One module is different");
    expect(fit_text(t, { ...one_module_different, missing: [{ ...module, quantity: 3 }] }, "Guardian")).toBe("3 modules are different");
    expect(fit_text(t, { ...one_module_different, status: "not_listed" }, "Slasher")).toBe("The fleet didn't ask for a Slasher");
  });

  it("pairs what was asked with what was flown, and leaves a gap when one side is shorter", () => {
    const [asked] = one_module_different.missing;
    expect(module_pairs({ ...one_module_different, extra: [] })).toEqual([{ asked, flown: undefined }]);
  });
});

it("says why a killmail can't be claimed, the first reason first", () => {
  expect(claim_blocked(t, guardian_killmail)).toBeNull();
  expect(claim_blocked(t, { ...guardian_killmail, filed: true, expired: true })).toBe("This killmail is already submitted.");
  expect(claim_blocked(t, { ...guardian_killmail, amount: 0 })).toBe("SRP doesn't cover it.");
  expect(claim_blocked(t, { ...guardian_killmail, expired: true })).toBe("Not submitted in time.");
  expect(claim_blocked(t, { ...guardian_killmail, fleet_check: { in_fleet: false, problem: "You weren't in this fleet", fit_check: null } })).toBe("You weren't in this fleet");
});

it("tells a pilot to add the character instead of repeating the API's words", () => {
  expect(claim_error(t, new Error("Error: Character does not belong to user"))).toMatch(/Add it on your Account page/);
  expect(claim_error(t, new Error("Killmail link not valid"))).toBe("Killmail link not valid");
});

it("builds the dialog's address from what is known", () => {
  expect(claim_url((path) => path)).toBe("/partials/srp_claim_component/");
  expect(claim_url((path) => path, { fleet_id: 1, killmail_id: undefined })).toBe("/partials/srp_claim_component/?fleet_id=1");
});

describe("fetch_my_losses", () => {
  beforeEach(() => { api.get_fleet_srp.mockReset(); });

  it("lists open losses, then waiting claims, then this month's rejections", async () => {
    const ago = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString();
    api.get_srp_losses.mockResolvedValue([guardian_loss]);
    api.get_fleet_srp.mockImplementation(async (_: string, { status }: { status: string }) =>
      status === "pending" ?
        [{ ...guardian_claim, killmail_id: 2 }] :
        [
          { ...guardian_claim, killmail_id: 3, status, denied_at: ago(3), denial_reason: "Wrong refit." },
          { ...guardian_claim, killmail_id: 2, status, denied_at: ago(3) },
          { ...guardian_claim, killmail_id: 4, status, denied_at: ago(31) },
          { ...guardian_claim, killmail_id: 5, status, denied_at: null },
        ]);
    const losses = await fetch_my_losses("token", 7);
    expect(losses.map(({ killmail_id, status }) => [killmail_id, status])).toEqual([
      [131000001, "available"], [2, "pending"], [3, "rejected"],
    ]);
    expect(losses[2].reason).toBe("Wrong refit.");
    // Only their own claims are asked for.
    expect(api.get_fleet_srp).toHaveBeenCalledWith("token", { status: "pending", user_id: 7 });
  });
});
