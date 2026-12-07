import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import SelectableCard from "@components/blocks/SelectableCard.astro";

const source = readFileSync(
  resolve(__dirname, "../../../src/components/blocks/SelectableCard.astro"),
  "utf8",
);

test("a picked card outlines the whole card, not only the corner square (#3418)", async () => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(SelectableCard, {
    props: { image: "some-image", label: "Logistics", name: "tag", value: 1, checked: true },
  });

  // The card sits right after the checkbox, which the outline rule targets.
  const input = html.match(/<input[^>]*>/)?.[0] ?? "";
  expect(input).toContain("selectable-card");
  expect(input).toMatch(/\bchecked\b/);
  expect(source).toMatch(/\.selectable-card:checked \+ \* \{\s*outline-color: var\(--green\);/);
});
