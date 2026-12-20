import { expect, test } from "vitest";
import { fitting_volume } from "@helpers/order_fits";

test("fitting m3 is per ship times the ships, at least one", () => {
  expect(fitting_volume(12.34, 3)).toBe(37);
  expect(fitting_volume(12.5, 0)).toBe(12.5);
});
