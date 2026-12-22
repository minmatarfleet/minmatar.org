// @vitest-environment node
import { expect, test } from "vitest";
import {
  can_sign_up,
  count_text,
  hangar_of,
  role_cards,
  same_as_last,
  who_is_coming,
  type FleetShipsView,
} from "@helpers/fleet_coming";
import { composition_hulls, lines_kept, wanted_lines, wanted_ships } from "@helpers/fleet_wanted";
import { useTranslations } from "@i18n/utils";
import { coming_before_ships, coming_with_one, coming_with_three, fleet_ships_view } from "../../rust/fixtures/features/fleets";

const t = useTranslations("en");
const cards = (view: FleetShipsView) => Object.fromEntries(role_cards(view, t).map((card) => [card.key, count_text(card, t)]));

test("a role counts the ships asked for, and everyone where nothing was asked", () => {
  // Remote Repair: 2 Scimitars of 6. Capitals: nothing asked, nobody.
  expect(cards(fleet_ships_view)).toMatchObject({ damage: "12 of 30", "remote-repair": "2 of 6", capitals: "0" });
  expect(cards({ ...fleet_ships_view, targets: [] })).toMatchObject({ damage: "15", "remote-repair": "2" });
});

test("a line over several hulls has no count of its own per ship", () => {
  const [line] = fleet_ships_view.targets;
  const both = { ...line, name: "DPS", ship_type_ids: [24702, 587], target: 40 };
  const [damage] = role_cards({ ...fleet_ships_view, targets: [both] }, t);
  expect(count_text(damage, t)).toBe("15 of 40");
  expect(damage.ships.map(({ target }) => target)).toEqual([null, null]);
});

test("two fits of one hull go by the fit's name", () => {
  const [hurricane] = fleet_ships_view.composition;
  const second = { ...hurricane, key: "f:9", fitting_id: 9, name: "[FL33T] Shield Hurricane" };
  const [damage] = role_cards({ ...fleet_ships_view, composition: [hurricane, second] }, t);
  expect(damage.ships.map(({ title }) => title)).toEqual(["Hurricane", "Shield Hurricane"]);
});

test("who is coming: the ships asked for, then everyone else", () => {
  const who = who_is_coming(fleet_ships_view, t);
  expect(who.total).toBe(17);
  expect(who.rows.map(({ title, count, target }) => [title, count, target])).toEqual([["Hurricane", 12, 30], ["Scimitar", 2, 6]]);
  expect(who.others.map(({ title, count }) => [title, count])).toEqual([["Rifter", 3]]);
});

test("hidden names keep the counts", () => {
  const who = who_is_coming({ ...fleet_ships_view, volunteers: [] }, t);
  expect(who.total).toBe(17);
  expect(who.rows[0]).toMatchObject({ count: 12, pilots: [] });
});

test("a pilot with no ship yet is counted", () => {
  const who = who_is_coming(coming_before_ships, t);
  expect(who.total).toBe(1);
  expect(who.rows.map(({ pilots }) => pilots.map(({ character_name }) => character_name))).toEqual([["Arda Vell"]]);
});

test("same as your last fleet only while every ship is that fleet's", () => {
  expect(same_as_last(coming_with_three)).toBe(true);
  const [first, ...rest] = coming_with_three.coming!.characters;
  const changed = { ...coming_with_three.coming!, characters: [{ ...first, key: "f:1207" }, ...rest] };
  expect(same_as_last({ ...coming_with_three, coming: changed })).toBe(false);
  expect(same_as_last({ ...coming_with_three, coming: { ...coming_with_three.coming!, plan_same_doctrine: false } })).toBe(false);
});

test("a hangar says where, or only that they own one", () => {
  const pilot = coming_with_one.coming!.characters[0].character_id;
  expect(hangar_of(coming_with_one, pilot, 24702)).toBe("Amamake");
  expect(hangar_of(coming_with_one, pilot, 11978)).toBeNull();
  const [row] = coming_with_one.hangar.hangars;
  expect(hangar_of({ hangar: { lines_by_ship: [], hangars: [{ ...row, parked: [] }] } }, pilot, 24702)).toBe(true);
});

test("no sign-up when the fleet is over or the answer couldn't be read", () => {
  expect(can_sign_up(fleet_ships_view)).toBe(true);
  expect(can_sign_up({ ...fleet_ships_view, fleet: { ...fleet_ships_view.fleet, status: "cancelled" } })).toBe(false);
  expect(can_sign_up({ ...fleet_ships_view, coming: null })).toBe(false);
});

test("what to bring: a row per hull, a shared line kept as one, counts read back", () => {
  const hulls = composition_hulls(fleet_ships_view.composition);
  const shared = { ...fleet_ships_view.targets[0], id: 8, name: "Dreads", target: 5, ship_type_ids: [73790], group_ids: [485] };
  const targets = [...fleet_ships_view.targets, shared];
  expect(wanted_ships(hulls, targets).map(({ field, count }) => [field, count])).toEqual([
    ["line_8", 5], ["ship_24702", 30], ["ship_634", 0], ["ship_11978", 6], ["ship_587", 0],
  ]);
  const form = new FormData();
  form.set("line_8", "7");
  form.set("ship_24702", "0");
  form.set("ship_11978", "-3");
  form.set("ship_587", "4000");
  expect(wanted_lines(form, hulls, targets)).toEqual([
    { name: "Dreads", target: 7, ship_type_ids: [73790], group_ids: [485] },
    { name: "Rifter", target: 999, ship_type_ids: [587], group_ids: [] },
  ]);
});

test("a new doctrine keeps only the lines its ships can fill", () => {
  expect(lines_kept([{ ship_id: 11978, name: "Scimitar" }], fleet_ships_view.targets).map(({ name }) => name)).toEqual(["Scimitar"]);
});

test("a line for a ship class survives another doctrine, with no hull to picture", () => {
  const logistics = { ...fleet_ships_view.targets[0], id: 9, name: "Logistics", target: 10, ship_type_ids: [], group_ids: [832] };
  const hulls = [{ ship_id: 587, name: "Rifter" }];
  const kept = lines_kept(hulls, [...fleet_ships_view.targets, logistics]);
  expect(wanted_ships(hulls, kept)[0]).toEqual({ field: "line_9", name: "Logistics", ship_id: null, count: 10 });
  const form = new FormData();
  form.set("line_9", "10");
  expect(wanted_lines(form, hulls, kept)).toEqual([{ name: "Logistics", target: 10, ship_type_ids: [], group_ids: [832] }]);
});
