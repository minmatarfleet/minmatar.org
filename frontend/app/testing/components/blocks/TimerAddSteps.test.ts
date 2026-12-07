/**
 * Add a timer: when Send finds the timer already on the board (IND-11
 * follow-up), the dialog says Already reported and links to that timer.
 */
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import TimerAddSteps from "../../../src/components/blocks/structures/TimerAddSteps.astro";

const STATE = {
  structure_type: "fortizar", system_name: "Sosala", name: "Testing", state: "armor",
  timer: "2026-12-20T12:00:00.000Z", corporation_name: "Enemy Corp",
};

test("an alliance pilot's Already reported links to the timer on the board", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(TimerAddSteps, {
    props: { step: "owner", state: STATE, already_reported: { id: 77 } },
  });
  expect(html).toContain("Already reported.");
  expect(html).toContain('href="/intel/timers/active/#structure-timer-77"');
});

test("Already reported without a visible timer shows no link", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(TimerAddSteps, {
    props: { step: "owner", state: STATE, already_reported: { id: null } },
  });
  expect(html).toContain("Already reported.");
  expect(html).not.toContain("See the timer");
});
