/**
 * The orders summary said "nothing" three times for an empty selection: the
 * filter list's message, empty stat cards and "Nothing to summarize"
 * (#3425). It now says it once.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

// The date helper reads build-time format env the test run doesn't set.
vi.mock("@helpers/date", () => ({ days_diff: () => 30 }));
import OpenOrdersProfitSummaryResults from "@components/blocks/industry/guide-order-summary/OpenOrdersProfitSummaryResults.astro";
import type { OrdersProfitSummary } from "@dtypes/api.minmatar.org";

const ORDER = {
  id: 1,
  public_short_code: "ABC",
  needed_by: "2099-01-01",
  location_label: "Amamake",
  fulfilled_at: null,
  item_count: 1,
  item_type_ids: [644],
  included: false,
};

function summary(overrides: Partial<OrdersProfitSummary> = {}): OrdersProfitSummary {
  return {
    orders: [ORDER],
    rows: [],
    totals: {
      total_order_amount: 0,
      total_profit: 0,
      line_count: 0,
      total_qty: 0,
      best_name: null,
      best_profit: null,
      worst_name: null,
      worst_profit: null,
    },
    assumptions: ["Build cost at Amamake."],
    facility_key: "amamake",
    compressed: true,
    pending_count: 0,
    ...overrides,
  };
}

const render = async (props: Record<string, unknown>) => {
  const container = await AstroContainer.create();
  return container.renderToString(OpenOrdersProfitSummaryResults, { props });
};

test("orders in range but none selected: one callout, no empty stat cards", async () => {
  const result = await render({ summary: summary(), facility_label: "Amamake" });
  expect(result).toContain("Nothing to summarize");
  expect(result).not.toContain("Total order amount");
  expect(result).not.toContain("Assumptions");
});

test("no orders in range: the filter list already says so, the results stay empty", async () => {
  const result = await render({ summary: summary({ orders: [] }), facility_label: "Amamake" });
  expect(result).not.toContain("Nothing to summarize");
  expect(result).not.toContain("Total order amount");
});

test("orders still being costed keep the metrics, which say Calculating", async () => {
  const result = await render({
    summary: summary({ orders: [{ ...ORDER, included: true }], pending_count: 1 }),
    facility_label: "Amamake",
  });
  expect(result).toContain("Calculating…");
  expect(result).not.toContain("Nothing to summarize");
});
