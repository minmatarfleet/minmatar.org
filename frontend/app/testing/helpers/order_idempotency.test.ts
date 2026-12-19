// @vitest-environment node
/**
 * The order form's idempotency key (IND-3 follow-up): the same order sent
 * again in the same minute repeats the key, so the API makes one order; a
 * later minute or a different order gets a new key.
 */
import { expect, test } from "vitest";
import { order_idempotency_key } from "@helpers/order_idempotency";

const ORDER = {
  needed_by: "2026-12-20",
  character_id: 9,
  location_id: 1,
  contract_to: "Builder",
  campaign_id: null,
  items: [
    { eve_type_id: 644, quantity: 2 },
    { eve_type_id: 587, quantity: 10 },
  ],
};

test("the same order in the same minute gets the same key", () => {
  const first = order_idempotency_key(ORDER, new Date("2026-12-07T12:00:05Z"));
  const second = order_idempotency_key(
    { ...ORDER, items: [...ORDER.items].reverse() },
    new Date("2026-12-07T12:00:55Z"),
  );
  expect(first).toBe(second);
  expect(first).toMatch(/^[0-9a-f]{64}$/);
});

test("the same order a minute later gets a new key", () => {
  const first = order_idempotency_key(ORDER, new Date("2026-12-07T12:00:05Z"));
  const later = order_idempotency_key(ORDER, new Date("2026-12-07T12:01:05Z"));
  expect(later).not.toBe(first);
});

test("a different quantity in the same minute gets a new key", () => {
  const now = new Date("2026-12-07T12:00:05Z");
  const changed = { ...ORDER, items: [{ eve_type_id: 644, quantity: 3 }, ORDER.items[1]] };
  expect(order_idempotency_key(changed, now)).not.toBe(order_idempotency_key(ORDER, now));
});

test("ticking Fitting included in the same minute gets a new key", () => {
  const now = new Date("2026-12-07T12:00:05Z");
  const fitted = {
    ...ORDER,
    items: [{ eve_type_id: 644, quantity: 2, fit_eft: "[Hurricane, Brawler]" }, ORDER.items[1]],
  };
  expect(order_idempotency_key(fitted, now)).not.toBe(order_idempotency_key(ORDER, now));
});
