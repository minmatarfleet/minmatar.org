import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { describe, expect, test } from "vitest";
import ErrorRefetch from "@components/blocks/ErrorRefetch.astro";

async function render(error: { message: string; cause?: number }) {
  const container = await AstroContainer.create();
  const result = await container.renderToString(ErrorRefetch, {
    props: { args: { partial: "/partials/fleet_schedule_component", error, delay: 0 } },
  });
  return new DOMParser().parseFromString(result, "text/html");
}

// #3411 / #3412: a red-circle emoji rendered as a missing-glyph box on systems without an emoji font.
describe("ErrorRefetch icon", () => {
  test("a retrying error shows an aria-hidden SVG icon, not an emoji", async () => {
    const doc = await render({ message: "Could not load the fleet schedule." });
    const icon = doc.querySelector(".error-refetch-icon");

    expect(icon?.getAttribute("aria-hidden")).toBe("true");
    expect(icon?.querySelector("svg")).not.toBeNull();
    expect(doc.body.textContent).toContain("Could not load the fleet schedule.");
    expect(doc.body.textContent).not.toMatch(/\p{Extended_Pictographic}/u);
    expect(doc.querySelector(".loading")).not.toBeNull();
  });

  test("an HTTP error with no retry shows the same icon, not an emoji", async () => {
    const doc = await render({ message: "Fleet service returned an error.", cause: 502 });
    const icon = doc.querySelector(".error-refetch-icon");

    expect(icon?.getAttribute("aria-hidden")).toBe("true");
    expect(icon?.querySelector("svg")).not.toBeNull();
    expect(doc.body.textContent).toContain("Fleet service returned an error.");
    expect(doc.body.textContent).not.toMatch(/\p{Extended_Pictographic}/u);
    expect(doc.querySelector(".loading")).toBeNull();
  });
});
