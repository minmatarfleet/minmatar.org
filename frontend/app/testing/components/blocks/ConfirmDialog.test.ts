import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import ConfirmDialog from "@components/blocks/ConfirmDialog.astro";

async function render_buttons() {
  const container = await AstroContainer.create();
  const result = await container.renderToString(ConfirmDialog, {});
  const doc = new DOMParser().parseFromString(result, "text/html");
  const yes = doc.querySelector('[confirm-dialog-action="accept"]');
  const no = doc.querySelector('[confirm-dialog-action="cancel"]');
  return { yes, no };
}

test("ConfirmDialog renders Yes and No buttons", async () => {
  const { yes, no } = await render_buttons();

  expect(yes?.textContent?.trim()).toBe("Yes");
  expect(no?.textContent?.trim()).toBe("No");
});

test("ConfirmDialog Yes is the green success action and No the red destructive one", async () => {
  const { yes, no } = await render_buttons();

  // TRB-10 (#3456): both were fleet-red, so confirm and cancel looked the same.
  expect(yes?.getAttribute("style")).toContain("--button_background_color: var(--green)");
  expect(no?.getAttribute("style")).toContain("--button_background_color: var(--fleet-red)");
});
