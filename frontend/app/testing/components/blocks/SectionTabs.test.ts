import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import SectionTabs from "@components/blocks/SectionTabs.astro";

const tabs = [
  { id: "systems", label: "Systems" },
  { id: "fleets", label: "Fleets" },
];

test("one hashchange listener, wired to follow_hash", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: { tabs, aria_label: "Campaign", id_prefix: "campaign" },
  });

  // A second x-on:hashchange attribute is dropped by the HTML parser.
  expect(result.match(/x-on:hashchange\.window=/g)).toHaveLength(1);
  expect(result).toContain('x-on:hashchange.window="follow_hash()"');
  expect(result).toContain('id="campaign-tab-systems"');
  expect(result).toContain('aria-controls="campaign-panel-fleets"');
});

test("same-page hash links are followed on click", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: { tabs, aria_label: "Campaign", id_prefix: "campaign" },
  });

  // ClientRouter navigates #hash links with pushState, so no hashchange fires.
  expect(result).toContain('x-on:click.window="follow_link($event)"');
  expect(result).toContain("a[href^=");
});

test("hash aliases reach the tab state", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: {
      tabs,
      aria_label: "Campaign",
      id_prefix: "campaign",
      hash_aliases: { "campaign-system-": "systems" },
    },
  });

  expect(result).toContain("campaign-system-");
  expect(result).toContain("tab_for(hash)");
});

test("an icon tab keeps its label for screen readers", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: {
      tabs: [...tabs, { id: "settings", label: "Settings", icon: "cog" }],
      aria_label: "Fleet",
      id_prefix: "fleet",
    },
  });

  expect(result).toContain("section-tab--icon");
  expect(result).toContain('title="Settings"');
  expect(result).toMatch(/visually-hidden[^>]*>Settings</);
});

test("the default row renders a hidden More menu with a link per tab", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: { tabs, aria_label: "Campaign", id_prefix: "campaign" },
  });

  expect(result).toContain("section-tabs-bar--overflow");
  expect(result).toContain("this.more_start()");
  // Hidden until the row is measured, so without JS the tabs wrap as before.
  expect(result).toMatch(/class="\[ section-tabs-more \]" x-show="more_hidden\.length &gt; 0" x-bind:data-flag="[^"]*" style="display: none"/);
  // The More menu sits outside the tablist, which holds only tabs.
  const tablist = result.match(/role="tablist"[\s\S]*?<\/div>/)?.[0] ?? "";
  expect(tablist).not.toContain("section-tabs-more");
  // Menu items are links that select their tab (#hash tabs keep the click-follow behaviour).
  expect(result).toContain('href="#fleets"');
  expect(result).toContain("select(&quot;fleets&quot;)");
  expect(result).toContain('aria-haspopup="true"');
  expect(result).toContain(">More<");

  // The rendered Alpine state (with the embedded overflow calculation) is valid JS.
  const x_data = result.match(/x-data="([^"]*)"/)?.[1] ?? "";
  const source = x_data.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
  expect(source).toContain("function section_tabs_overflow");
  expect(() => new Function(`return (${source})`)).not.toThrow();
});

test("pills and compact keep wrapping, with no More menu", async () => {
  const container = await AstroContainer.create();
  for (const variant of ["pills", "compact"]) {
    const result = await container.renderToString(SectionTabs, {
      props: { tabs, aria_label: "Range", id_prefix: "range", variant },
    });
    expect(result).not.toContain("section-tabs-bar--overflow");
    expect(result).not.toContain('class="[ section-tabs-more ]"');
    expect(result).not.toContain("this.more_start()");
  }
});

test("link mode gets the More menu with real links", async () => {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: {
      tabs: [
        { id: "overview", label: "Overview", href: "/tribes/1/" },
        { id: "members", label: "Members", href: "/tribes/1/members/" },
      ],
      aria_label: "Tribe pages",
      id_prefix: "tribe",
      active_tab: "members",
    },
  });

  expect(result).toContain("section-tabs-bar--overflow");
  expect(result).toContain("ids.indexOf(&quot;members&quot;)");
  expect(result).toContain('href="/tribes/1/members/"');
  expect(result).not.toContain("select(");
});

/** The rendered Alpine state as an object, with its $nextTick held until `run_ticks()`. */
async function tab_state() {
  const container = await AstroContainer.create();
  const result = await container.renderToString(SectionTabs, {
    props: { tabs, aria_label: "Campaign", id_prefix: "campaign", sync_hash: false },
  });
  const x_data = result.match(/x-data="([^"]*)"/)?.[1] ?? "";
  const source = x_data.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");

  const body = { name: "body" };
  const old_tab = { name: "systems tab" };
  const page = { activeElement: old_tab as object, body };
  const new_tab = { name: "fleets tab", focus: () => { page.activeElement = new_tab } };
  const ticks: (() => void)[] = [];
  const state = new Function("document", `return (${source})`)(page);
  state.$refs = { tab_bar: { contains: (el: object) => el === old_tab || el === new_tab }, "tab-fleets": new_tab };
  state.$nextTick = (callback: () => void) => ticks.push(callback);
  state.more_fit = () => {};
  return { state, page, body, new_tab, run_ticks: () => ticks.splice(0).forEach((tick) => tick()) };
}

test("picking a tab focuses it", async () => {
  const { state, page, new_tab, run_ticks } = await tab_state();
  state.select("fleets");
  run_ticks();
  expect(page.activeElement).toBe(new_tab);
});

test("a tab picked from the More menu is focused when its menu item disappears", async () => {
  const { state, page, body, new_tab, run_ticks } = await tab_state();
  page.activeElement = { name: "menu item" };
  state.select("fleets");
  page.activeElement = body;
  run_ticks();
  expect(page.activeElement).toBe(new_tab);
});

test("a late tick doesn't take focus back from the opened panel", async () => {
  const { state, page, run_ticks } = await tab_state();
  const field = { name: "a field in the panel" };
  state.select("fleets");
  page.activeElement = field;
  run_ticks();
  expect(page.activeElement).toBe(field);
});
