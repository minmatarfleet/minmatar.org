import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import EveTimeInput from "@components/blocks/manage/EveTimeInput.astro";

async function render(props: Record<string, unknown>) {
  const container = await AstroContainer.create();
  return container.renderToString(EveTimeInput, { props: { id: "start", name: "start_at", label: "Starts", ...props } });
}

const box = (html: string, id: string) => html.match(new RegExp(`<input[^>]*id="${id}"[^>]*>`))?.[0] ?? "";

test("An EVE time is a date box and a 24-hour time box, not the browser's own", async () => {
  const html = await render({ value: "2026-12-30T18:05:00Z", required: true });

  expect(html).not.toContain("datetime-local");
  expect(box(html, "start")).toContain('value="2026-12-30"');
  expect(box(html, "start-clock")).toContain('value="18:05"');
  expect(box(html, "start-clock")).toContain("time_24hr");
  expect(box(html, "start-clock")).toContain('aria-label="Starts, EVE time"');
  // One posted field, as ISO UTC.
  expect(html).toMatch(/<input type="hidden" name="start_at" value="2026-12-30T18:05:00Z"/);
});

test("A stored time with an offset shows in EVE time", async () => {
  const html = await render({ value: "2026-12-31T23:30:00-05:00" });

  expect(box(html, "start")).toContain('value="2027-01-01"');
  expect(box(html, "start-clock")).toContain('value="04:30"');
});

test("A blank optional time asks for the other half once one is filled", async () => {
  const html = await render({ value: null });

  expect(html).toMatch(/name="start_at" value(="")? x-bind/);
  expect(box(html, "start")).toContain('x-bind:required="Boolean(eve_clock)"');
  expect(box(html, "start-clock")).toContain('x-bind:required="Boolean(eve_date)"');
});
