import { expect, test } from "vitest";
import { fit_content_groups, fitting_volume } from "@helpers/order_fits";

test("fitting contents group as modules, drones and cargo, empty groups left out", () => {
  const groups = fit_content_groups([
    { eve_type_id: 3, eve_type_name: "Ammo", quantity: 102, group: "cargo" },
    { eve_type_id: 1, eve_type_name: "Gun", quantity: 2, group: "module" },
  ]);
  expect(groups.map((g) => g.group)).toEqual(["module", "cargo"]);
  expect(fit_content_groups(null)).toEqual([]);
});

test("fitting m3 is per ship times the ships, at least one", () => {
  expect(fitting_volume(12.34, 3)).toBe(37);
  expect(fitting_volume(12.5, 0)).toBe(12.5);
});
