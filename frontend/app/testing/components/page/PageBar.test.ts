import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { describe, expect, test } from "vitest";
import PageBar from "@components/page/PageBar.astro";
import { browsing_corporations_path, is_browsing_corporations } from "@helpers/corporations/detail";

async function bar(slots: Record<string, string> = {}) {
  const html = await (await AstroContainer.create()).renderToString(PageBar as never, { slots });
  return { html, section: html.match(/<section[^>]*>/)?.[0] ?? "" };
}

describe("PageBar", () => {
  test("is hidden until the page has something for it", async () => {
    expect((await bar()).section).toContain("display: none");
    // Viewport always passes the slot on, empty on most pages.
    expect((await bar({ switcher: " " })).section).toContain("display: none");
  });

  test("is there from the start with a switcher", async () => {
    const { html, section } = await bar({ switcher: '<nav aria-label="Jump"></nav>' });
    expect(section).not.toContain("display: none");
    expect(section).not.toContain("x-cloak");
    expect(html).toContain('<nav aria-label="Jump">');
  });
});

describe("browsing corporations", () => {
  const browsing = (path: string) => is_browsing_corporations(new URL(path, "http://localhost").searchParams);

  test("only links from Our corporations count", () => {
    const page = "/alliance/corporations/rattini-tribe/";
    expect(browsing(browsing_corporations_path(page))).toBe(true);
    expect(browsing(page)).toBe(false);
    expect(browsing(`${page}?via=abc`)).toBe(false);
    expect(browsing(`${page}?browse=1`)).toBe(false);
  });
});
