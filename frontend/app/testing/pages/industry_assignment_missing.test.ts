// @vitest-environment node
/**
 * The contract and invoice pages showed "🔴 The assignment does not exist."
 * when the order had no such assignment. Without an emoji font the 🔴 is a
 * missing-glyph box (#3411), so the message is a plain EmptyState.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test, vi } from "vitest";

vi.mock("@helpers/request_user", () => ({
  get_request_user: () => ({ auth_token: "token", user: { user_id: 1 } }),
}));
vi.mock("@helpers/api.minmatar.org/industry", async (original) => ({
  ...(await original<typeof import("@helpers/api.minmatar.org/industry")>()),
  get_order_by_id: vi.fn(async (id: number) => ({ id, items: [] })),
}));

import Contract from "../../src/pages/industry/orders/contract.astro";
import Invoice from "../../src/pages/industry/orders/invoice.astro";
import InvoicePartial from "../../src/pages/partials/deivery_contract_invoice_component.astro";

async function render(Page: any, path: string) {
  const container = await AstroContainer.create();
  return container.renderToString(Page, {
    request: new Request(`http://localhost:4321${path}`),
  });
}

const QUERY = "?order_id=42&item_id=1&assignment_id=1&item_count=1";

test("the contract page shows a missing assignment as an empty state without an emoji", async () => {
  const html = await render(Contract, `/industry/orders/contract/${QUERY}`);
  expect(html).toContain("empty-state");
  expect(html).toContain("The assignment does not exist.");
  expect(html).not.toContain("🔴");
});

test("the invoice page shows a missing assignment as an empty state without an emoji", async () => {
  const html = await render(Invoice, `/industry/orders/invoice/${QUERY}`);
  expect(html).toContain("empty-state");
  expect(html).toContain("The assignment does not exist.");
  expect(html).not.toContain("🔴");
});

test("the invoice partial shows a missing assignment as an empty state without an emoji", async () => {
  const html = await render(InvoicePartial, `/partials/deivery_contract_invoice_component${QUERY}`);
  expect(html).toContain("empty-state");
  expect(html).toContain("The assignment does not exist.");
  expect(html).not.toContain("🔴");
});
