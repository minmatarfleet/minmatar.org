import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { beforeAll, describe, expect, test } from "vitest";

// public/js scripts are plain globals; load it the way the page does.
beforeAll(() => {
    (0, eval)(readFileSync(resolve(__dirname, "../../public/js/analytics_redact.js"), "utf8"));
});

const redact = (event: any) => (globalThis as any).redact_analytics_event(event);

const LINK = "mumble://Rhea%20Varn:example-one-time-token_123@voice.minmatar.org:64738/?title=Minmatar%20Fleet&version=1.2.0";
const SAFE = "mumble://Rhea%20Varn:[redacted]@voice.minmatar.org:64738/?title=Minmatar%20Fleet&version=1.2.0";

describe("analytics redaction", () => {
    test("an Open Mumble click keeps the name and drops the token from the elements chain", () => {
        const event = redact({
            event: "$autocapture",
            properties: { elements_chain: `a.button:attr__href="${LINK}"href="${LINK}"nth-child="1";div.voice-opening:attr__data-url="${LINK}"` },
        });
        expect(event.properties.elements_chain).not.toContain("example-one-time-token");
        expect(event.properties.elements_chain).toContain(`href="${SAFE}"`);
        expect(event.properties.elements_chain).toContain(`attr__data-url="${SAFE}"`);
    });

    test("the token is dropped wherever it sits: nested elements, arrays, $set", () => {
        const event = redact({
            properties: { $elements: [{ attr__href: LINK, $el_text: "Open Mumble" }], $external_click_url: LINK },
            $set: { last_link: LINK },
        });
        expect(event.properties.$elements[0].attr__href).toBe(SAFE);
        expect(event.properties.$elements[0].$el_text).toBe("Open Mumble");
        expect(event.properties.$external_click_url).toBe(SAFE);
        expect(event.$set.last_link).toBe(SAFE);
    });

    test("ordinary links, emails and page urls are left alone", () => {
        const properties = {
            $current_url: "https://my.minmatar.org/voice",
            href: "https://www.mumble.info/downloads/",
            text: "write to pilot@minmatar.org",
            server: "mumble://voice.minmatar.org:64738/",
        };
        expect(redact({ properties: { ...properties } }).properties).toEqual(properties);
    });

    test("an event with no properties, or nothing at all, passes through", () => {
        expect(redact({ event: "$pageview" })).toEqual({ event: "$pageview" });
        expect(redact(null)).toBeNull();
    });
});
