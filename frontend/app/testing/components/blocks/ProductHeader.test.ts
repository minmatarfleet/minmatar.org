import { experimental_AstroContainer as AstroContainer } from "astro/container";
import { expect, test } from "vitest";
import ProductHeader from "@components/blocks/ProductHeader.astro";
import { product } from "./product_fixtures";

test("a product with a blueprint gets Overview and Build tabs and a planner link", async () => {
    const container = await AstroContainer.create();
    const result = await container.renderToString(ProductHeader, {
        props: { product: product(), view: "build" },
    });

    expect(result).toContain("Abaddon");
    expect(result).toContain('href="/industry/products/174/build/"');
    expect(result).toMatch(/aria-current="page"[^>]*>\s*Build/);
    expect(result).toContain("/industry/orders/planner?type_id=24692");
});

test("a harvested item has no Build tab or planner", async () => {
    const container = await AstroContainer.create();
    const result = await container.renderToString(ProductHeader, {
        props: { product: product({ strategy: "harvested", blueprint_or_reaction_type_id: 0 as unknown as number }), view: "overview" },
    });

    expect(result).not.toContain("/build/");
    expect(result).not.toContain("planner");
    expect(result).toContain("Harvested");
});

test("Order this shows only to pilots who may place orders (#3451)", async () => {
    const container = await AstroContainer.create();
    const hidden = await container.renderToString(ProductHeader, {
        props: { product: product(), view: "overview" },
    });
    expect(hidden).not.toContain("/industry/orders/create");

    const shown = await container.renderToString(ProductHeader, {
        props: { product: product(), view: "overview", can_order: true },
    });
    expect(shown).toContain("/industry/orders/create?type_id=24692");
});

test("Order this is a bordered secondary button, not bare text (#3416)", async () => {
    const container = await AstroContainer.create();
    const shown = await container.renderToString(ProductHeader, {
        props: { product: product(), view: "overview", can_order: true },
    });
    const order_link = shown.match(/<a[^>]*href="\/industry\/orders\/create\?type_id=24692"[^>]*>/)?.[0] ?? "";
    expect(order_link).toMatch(/class="[^"]*\boutline\b/);
});
