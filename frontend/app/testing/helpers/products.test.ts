import { describe, expect, it } from "vitest";
import {
    amount_text,
    isk_amount,
    load_insights,
    poll_url,
    PRODUCT_TABS,
    PRODUCT_WAYS,
    products_of_tab,
    products_path,
    read_product_tab,
    units_amount,
    WAY_COLOURS,
} from "@helpers/products";
import { insights_ship, products_moved } from "../../rust/fixtures/features/products";

describe("amounts", () => {
    it("ISK has one decimal for billions and none for millions", () => {
        const cases: [number, string][] = [[79.5e9, "79.5 B"], [42e9, "42.0 B"], [424.4e6, "424 M"], [999.6e6, "1.0 B"], [1.25e12, "1.3 T"], [31_400, "31 k"], [950, "950"]];
        for (const [isk, expected] of cases) expect(amount_text(isk_amount(isk))).toBe(expected);
    });

    it("units stay whole until ten thousand", () => {
        const cases: [number, string][] = [[1, "1"], [6819, "6,819"], [9999.7, "10 k"], [47_500, "47.5 k"], [130_200, "130 k"], [5.7e6, "5.7 M"], [283e6, "283 M"], [1.6e9, "1.6 B"]];
        for (const [units, expected] of cases) expect(amount_text(units_amount(units))).toBe(expected);
    });
});

describe("tabs and ways", () => {
    it("an unknown tab opens the ships, and each tab has its own address", () => {
        expect(read_product_tab("materials")).toBe("materials");
        for (const value of [null, "", "harvested"]) expect(read_product_tab(value)).toBe("ships");
        expect(PRODUCT_TABS.map(products_path)).toEqual(["/industry/products/", "/industry/products/?tab=components", "/industry/products/?tab=materials"]);
    });

    it("no tab uses a colour twice", () => {
        for (const tab of PRODUCT_TABS) {
            const colours = PRODUCT_WAYS[tab].map((way) => WAY_COLOURS[way]);
            expect(new Set(colours).size).toBe(colours.length);
        }
    });

    it("lists one tab, the most ISK first and ties by name", () => {
        expect(products_of_tab(products_moved, "ships").map(({ name }) => name)).toEqual(["Typhoon", "Revelation", "Hurricane", "Vexor", "Bhaalgorn", "Rifter"]);
        const still = products_moved.filter(({ id }) => id === 6);
        expect(products_of_tab([{ ...still[0], name: "Slasher" }, still[0]], "ships").map(({ name }) => name)).toEqual(["Rifter", "Slasher"]);
    });
});

describe("the figures of a page", () => {
    const partial_url = "/partials/x?product_id=1";
    const load = (answer: () => Promise<any>, attempt = 0) => load_insights(answer, { partial_url, attempt });

    it("are ready, on their way, or given up on", async () => {
        expect((await load(async () => insights_ship)).status).toBe("ready");
        expect(await load(async () => ({ ready: false }))).toEqual({ status: "loading", poll_url: `${partial_url}&attempt=1` });
        expect((await load(async () => ({ ready: false }), 12)).status).toBe("slow");
        expect(poll_url(partial_url, 12)).toBeNull();
    });

    it("are hidden from a pilot who isn't a member, and an error can be retried", async () => {
        expect((await load(async () => { throw new Error("no", { cause: 403 }); })).status).toBe("hidden");
        expect((await load(async () => { throw new Error("down", { cause: 502 }); })).status).toBe("error");
    });
});
