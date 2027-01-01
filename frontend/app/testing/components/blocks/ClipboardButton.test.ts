import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import ClipboardButton from "@components/blocks/ClipboardButton.astro";

const render = async (props: Record<string, unknown>) => {
  const container = await AstroContainer.create();
  const html = await container.renderToString(ClipboardButton, { props: { id: "fit", ...props }, slots: { default: "eft" } });
  const page = new DOMParser().parseFromString(html, "text/html");
  return { button: page.querySelector("button")!, html };
};
const click = (button: Element) => button.getAttribute("x-on:click.stop.prevent");

test("ClipboardButton names what it copied", async () => {
  expect(click((await render({})).button)).toBe('copyFitToClipboard("fit", "Copied")');
  expect(click((await render({ copied_text: "Zoë's \"Wolf\" copied" })).button)).toBe('copyFitToClipboard("fit", "Zoë\'s \\"Wolf\\" copied")');
});

test("ClipboardButton passes its source to the copy call", async () => {
  expect(click((await render({ copied_text: "AC Wolf copied", source: "fitting" })).button)).toBe('copyFitToClipboard("fit", "AC Wolf copied", "fitting")');
});

test("ClipboardButton keeps its own words", async () => {
  const { button, html } = await render({ text: "Copy fit", copied_text: "AC Wolf copied" });
  expect(button.textContent?.trim()).toBe("Copy fit");
  expect(html).not.toContain("x-text=\"button_text\"");
});
