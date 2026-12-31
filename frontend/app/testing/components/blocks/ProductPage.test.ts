import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { afterAll, beforeAll, expect, test, vi } from "vitest";
import ProductAside from "@components/blocks/industry/ProductAside.astro";
import ProductMain from "@components/blocks/industry/ProductMain.astro";
import ProductPage from "@components/blocks/industry/ProductPage.astro";
import {
    insights_component,
    insights_material,
    insights_quiet,
    insights_ship,
    product_component,
    product_material,
    product_ship,
} from "../../../rust/fixtures/features/products";

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date("2026-12-28T12:00:00Z")); });
afterAll(() => { vi.useRealTimers(); });

const render = async (component: any, props: Record<string, unknown>) => {
    const container = await AstroContainer.create();
    return container.renderToString(component, { props });
};
const text = (html: string) => html.replace(/<(style|script)[\s\S]*?<\/\1>/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const ready = (insights: unknown) => ({ status: "ready", insights });

test("a ship has a planner link, a losses link and no tabs", async () => {
    const page = await render(ProductPage, { product: product_ship, state: ready(insights_ship) });
    expect(page).toContain("/industry/planner/?type_id=626");
    expect(page).toContain("https://zkillboard.com/ship/626/losses/");
    expect(page).not.toContain("/build/");
});

test("a material can only be sold to buyback", async () => {
    const page = await render(ProductPage, { product: product_material, state: ready(insights_material), can_order: true });
    expect(page).toContain('href="/market/buyback/"');
    expect(page).not.toContain("/industry/planner/?type_id");
    expect(page).not.toContain("/industry/orders/create");
    expect(page).not.toContain("zkillboard.com/ship");
});

test("Order shows only to pilots who may place orders, for what an order can hold (#3451)", async () => {
    const page = (over: object) => render(ProductPage, { product: product_ship, state: ready(insights_ship), can_order: true, ...over });
    expect(await page({ can_order: false })).not.toContain("/industry/orders/create");
    expect(await page({ product: { ...product_ship, strategy: "imported" } })).not.toContain("/industry/orders/create");
    const shown = await page({});
    const link = shown.match(/<a[^>]*href="\/industry\/orders\/create\?type_id=626"[^>]*>/)?.[0] ?? "";
    expect(link).toMatch(/class="[^"]*\bbutton\b/);
    expect(link).not.toContain('data-variant="primary"');
});

test("a visitor sees the recipe and a way to sign in, and no figures or help", async () => {
    const page = await render(ProductPage, { product: product_ship, state: { status: "signed_out" } });
    const words = text(page);
    expect(words).toContain("How much ISK does it move?");
    expect(words).toContain("Sign in with your main character");
    expect(words).not.toContain("Plan a build");
    expect(words).toContain("540,000");
    expect(words).not.toContain("Every number is a month");
    expect(words).not.toContain("Who builds it");
});

test("a pilot who isn't a member isn't asked to sign in again", async () => {
    const words = text(await render(ProductPage, { product: product_ship, state: { status: "hidden" } }));
    expect(words).not.toContain("How much ISK does it move?");
    expect(words).toContain("Made from");
});

test("ISK moved gives each way its units and ISK, or None", async () => {
    const words = text(await render(ProductMain, { product: product_ship, state: ready(insights_ship) }));
    expect(words).toContain("5.9 B a month");
    expect(words).toMatch(/Market 436 sold 5\.6 B/);
    expect(words).toMatch(/Contracts 8 sold 299 M/);
    expect(words).toMatch(/Orders None/);
    expect(text(await render(ProductMain, { product: product_component, state: ready(insights_component) }))).toMatch(/Builds 138 used 1\.1 B/);
});

test("an open order can be claimed on its page, with or without a system", async () => {
    const main = await render(ProductMain, { product: product_ship, state: ready(insights_ship) });
    expect(main).toContain('href="/industry/orders/3531/"');
    expect(text(main)).toContain("12 for Amamake by 4 Jan 2027");
    const nowhere = { ...insights_ship, needed: [{ ...insights_ship.needed[0], system_name: "" }] };
    expect(text(await render(ProductMain, { product: product_ship, state: ready(nowhere) }))).toContain("12 by 4 Jan 2027");
});

test("the chart has an amount for every week, and is left out when nothing moved", async () => {
    const main = await render(ProductMain, { product: product_ship, state: ready(insights_ship) });
    expect(main.match(/class="product-weeks__week[^"]*"|product-weeks__week \]/g)?.length).toBe(13);
    const quiet = text(await render(ProductMain, { product: product_ship, state: ready(insights_quiet) }));
    expect(quiet).toContain("None in the last 90 days");
    expect(quiet).not.toContain("Each week");
});

test("a recipe that makes several says for how many", async () => {
    const batch = { ...product_component, units_per_run: 200 };
    expect(text(await render(ProductMain, { product: batch, state: { status: "hidden" } }))).toContain("Made from For 200");
});

test("while the server works the figures out, the column asks for itself again", async () => {
    const main = await render(ProductMain, { product: product_ship, state: { status: "loading", poll_url: "/partials/x?attempt=1" } });
    expect(main).toContain('hx-get="/partials/x?attempt=1"');
    expect(main).toContain('hx-target="#product-main"');
});

test("five builders show, the rest on request, and nothing when there are none", async () => {
    const aside = await render(ProductAside, { insights: insights_ship });
    expect(aside.match(/<li/g)?.length).toBe(7);
    expect(aside.match(/<li[^>]*display: none/g)?.length).toBe(2);
    expect(text(aside)).toContain("Show all 7");
    expect(text(aside)).toMatch(/Market 43 from 13\.4M ISK/);
    expect(text(await render(ProductAside, { insights: insights_quiet }))).not.toContain("Who builds it");
});

test("a component has no contracts for sale, and a material has its ores instead", async () => {
    expect(text(await render(ProductAside, { insights: insights_component }))).not.toContain("Contracts");
    const material = text(await render(ProductAside, { insights: insights_material }));
    expect(material).not.toContain("For sale");
    expect(material).toContain("Per 1,000 m³ of ore");
});
