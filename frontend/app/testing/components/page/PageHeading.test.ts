import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { describe, expect, test } from "vitest";
import PageHeading from "@components/page/PageHeading.astro";
import PageFoot from "@components/page/PageFoot.astro";
import PageHelp from "@components/page/PageHelp.astro";
import { orders_tabs } from "@helpers/page_tabs";

const t = (key: string) => key;
const translatePath = (path: string) => path;
const TABS = orders_tabs(t as never, translatePath as never);

async function render(component: unknown, props: Record<string, unknown>, slots: Record<string, string> = {}) {
  const container = await AstroContainer.create();
  return container.renderToString(component as never, {
    props,
    slots,
    request: new Request("http://localhost/industry/orders/history/"),
  });
}

describe("PageHeading", () => {
  test("shows the title, count, primary, sibling tabs and toolbar", async () => {
    const html = await render(
      PageHeading,
      { title: "Orders", tabs: TABS, tabs_label: "Orders pages" },
      { count: "Showing 3 orders", primary: '<a href="/new">Create order</a>', toolbar: '<input type="search">' },
    );
    expect(html).toContain("Orders");
    expect(html).toContain("Showing 3 orders");
    expect(html).toContain("Create order");
    expect(html).toContain('href="/industry/orders/summary/"');
    expect(html).toContain('type="search"');
  });

  test("marks the tab for the current page", async () => {
    const html = await render(PageHeading, { title: "Orders", tabs: TABS, active_tab: "history" });
    const current = html.match(/<a[^>]*aria-current="page"[^>]*>/g) ?? [];
    expect(current.length).toBeGreaterThan(0);
    for (const link of current) expect(link).toContain("/industry/orders/history/");
  });

  test("shows the identifying picture left of the title", async () => {
    const html = await render(PageHeading, { title: "Rifter" }, { media: '<img alt="Rifter" src="/rifter.png">' });
    expect(html).toContain("page-heading__media");
    expect(html.indexOf('alt="Rifter"')).toBeLessThan(html.indexOf("Rifter</"));
  });

  test("a page without siblings or tools has no tab row", async () => {
    const html = await render(PageHeading, { title: "Moons" });
    expect(html).not.toContain("page-heading__nav");
  });
});

describe("PageFoot", () => {
  test("renders admin links in a labelled nav", async () => {
    const html = await render(PageFoot, {}, { default: '<a href="/manage">Manage timers</a>' });
    expect(html).toMatch(/<nav[^>]*aria-label="Admin tools"/);
    expect(html).toContain("Manage timers");
  });

  test("renders nothing when every link is gated off", async () => {
    const html = await render(PageFoot, {}, { default: "" });
    expect(html).not.toContain("page-foot");
  });
});

describe("PageHelp", () => {
  test("is a labelled ? button", async () => {
    const html = await render(PageHelp, {}, { dialog: "How orders work" });
    expect(html).toContain("page-help");
    expect(html).toMatch(/aria-label="Learn more"/);
  });
});
