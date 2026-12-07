import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import ConfirmDialog from "@components/blocks/ConfirmDialog.astro";

async function render_buttons() {
  const container = await AstroContainer.create();
  const result = await container.renderToString(ConfirmDialog, {});
  const doc = new DOMParser().parseFromString(result, "text/html");
  const accept = doc.querySelector('[confirm-dialog-action="accept"]');
  const cancel = doc.querySelector('[confirm-dialog-action="cancel"]');
  return { accept, cancel };
}

test("ConfirmDialog has no Yes/No: the buttons show the caller's labels (#3226)", async () => {
  const { accept, cancel } = await render_buttons();

  expect(accept?.textContent?.trim()).toBe("");
  expect(accept?.querySelector("[x-text]")?.getAttribute("x-text")).toBe("confirm_dialog_accept_label");
  expect(cancel?.querySelector("[x-text]")?.getAttribute("x-text")).toContain("confirm_dialog_cancel_label");
  expect(`${accept?.textContent} ${cancel?.textContent}`).not.toMatch(/\b(Yes|No)\b/);
});

test("ConfirmDialog accept is green, or the danger fill for a destructive action", async () => {
  const { accept } = await render_buttons();

  // TRB-10 (#3456): confirm and cancel must not look the same.
  const style = accept?.getAttribute("x-bind:style") ?? "";
  expect(style).toContain("--button_background_color: var(--green)");
  expect(style).toContain("--button_background_color: var(--fleet-red)");
  expect(style).toMatch(/^confirm_dialog_danger \?/);
});
