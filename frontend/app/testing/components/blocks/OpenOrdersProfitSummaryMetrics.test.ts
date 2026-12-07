/**
 * An order whose profit breakdown is still being computed has no figures
 * yet. The header said 0 ISK / 0 products, which reads as an empty order
 * (#3451 IND-7); it now says it is calculating.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

// The date helper reads build-time format env the test run doesn't set.
vi.mock("@helpers/date", () => ({ days_diff: () => 30 }));
import OpenOrdersProfitSummaryMetrics from "@components/blocks/industry/guide-order-summary/OpenOrdersProfitSummaryMetrics.astro";
import type { OrdersProfitSummary } from "@dtypes/api.minmatar.org";

function summary(overrides: Partial<OrdersProfitSummary> = {}): OrdersProfitSummary {
  return {
    orders: [{
      id: 1,
      public_short_code: "ABC",
      needed_by: "2099-01-01",
      location_label: "Amamake",
      fulfilled_at: null,
      item_count: 1,
      item_type_ids: [644],
      included: true,
    }],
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
    assumptions: [],
    facility_key: "amamake",
    compressed: true,
    pending_count: 0,
    ...overrides,
  };
}

test("an order still waiting for its breakdown says Calculating, not 0", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(OpenOrdersProfitSummaryMetrics, {
    props: { summary: summary({ pending_count: 1 }) },
  });
  expect(result.match(/Calculating…/g)?.length).toBe(3);
});

test("a computed order shows its figures", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(OpenOrdersProfitSummaryMetrics, {
    props: { summary: summary() },
  });
  expect(result).not.toContain("Calculating…");
});
