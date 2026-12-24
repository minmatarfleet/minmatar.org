// public/js/analytics_consent.js decides when Google Analytics, PostHog and
// Sentry replays may run: visitors in Europe (by browser time zone) are asked
// first, everyone else is counted unless they turn it off.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

const SOURCE = readFileSync(resolve(__dirname, "../../public/js/analytics_consent.js"), "utf8");
const KEY = "minmatar_analytics_consent";

function load(zone: string) {
    vi.spyOn(Intl, "DateTimeFormat").mockImplementation(
        () => ({ resolvedOptions: () => ({ timeZone: zone }) }) as unknown as Intl.DateTimeFormat,
    );
    delete (window as any).minmatar_consent;
    (0, eval)(SOURCE);
    return (window as any).minmatar_consent;
}

beforeEach(() => {
    localStorage.clear();
    delete (window as any)["ga-disable-G-H2HFG2XB2N"];
});

afterEach(() => {
    vi.restoreAllMocks();
});

describe("who is asked", () => {
    test("a visitor in Europe is asked, and nothing runs until they answer", () => {
        const consent = load("Europe/Berlin");
        expect(consent.should_ask()).toBe(true);
        expect(consent.allowed()).toBe(false);
    });

    test("European time zones outside Europe/ are asked too", () => {
        for (const zone of ["Europe/London", "Atlantic/Canary", "Atlantic/Reykjavik", "Atlantic/Faeroe", "Africa/Ceuta", "Asia/Nicosia"]) {
            const consent = load(zone);
            expect(consent.should_ask(), zone).toBe(true);
            expect(consent.allowed(), zone).toBe(false);
        }
    });

    test("a visitor elsewhere is not asked and is counted", () => {
        for (const zone of ["America/New_York", "Australia/Sydney", "Asia/Tokyo"]) {
            const consent = load(zone);
            expect(consent.should_ask(), zone).toBe(false);
            expect(consent.allowed(), zone).toBe(true);
        }
    });

    test("a browser that gives no time zone counts as elsewhere", () => {
        const consent = load("");
        expect(consent.should_ask()).toBe(false);
        expect(consent.allowed()).toBe(true);
    });
});

describe("the choice", () => {
    test("Allow starts what was waiting and is remembered", () => {
        const consent = load("Europe/Paris");
        const start = vi.fn();
        consent.when_allowed("posthog", start);
        expect(start).not.toHaveBeenCalled();

        consent.set(true);
        expect(start).toHaveBeenCalledTimes(1);
        expect(localStorage.getItem(KEY)).toBe("granted");
        expect(load("Europe/Paris").should_ask()).toBe(false);
        expect(load("Europe/Paris").allowed()).toBe(true);
    });

    test("No thanks starts nothing, is remembered and turns Google Analytics off", () => {
        const consent = load("Europe/Paris");
        const start = vi.fn();
        consent.when_allowed("posthog", start);

        consent.set(false);
        expect(start).not.toHaveBeenCalled();
        expect(localStorage.getItem(KEY)).toBe("denied");
        expect((window as any)["ga-disable-G-H2HFG2XB2N"]).toBe(true);
        expect(load("Europe/Paris").should_ask()).toBe(false);
        expect(load("Europe/Paris").allowed()).toBe(false);
    });

    test("anyone can turn it off, and the off hooks run", () => {
        const consent = load("America/Chicago");
        const stop = vi.fn();
        consent.when_denied("posthog", stop);

        consent.set(false);
        expect(stop).toHaveBeenCalledTimes(1);
        expect(load("America/Chicago").allowed()).toBe(false);
    });

    test("turning it off and on again on the same page runs the on hooks again", () => {
        const consent = load("America/Chicago");
        const start = vi.fn();
        const resume = vi.fn();
        consent.when_allowed("posthog", start);
        consent.when_granted("posthog", resume);
        expect(start).toHaveBeenCalledTimes(1);

        consent.set(false);
        consent.set(true);
        expect(start).toHaveBeenCalledTimes(1);
        expect(resume).toHaveBeenCalledTimes(1);
        consent.set(false);
        consent.set(true);
        expect(resume).toHaveBeenCalledTimes(2);
    });

    test("a hook registered again on a soft navigation runs once", () => {
        const consent = load("Europe/Rome");
        const first = vi.fn();
        const second = vi.fn();
        consent.when_allowed("google_analytics", first);
        consent.when_allowed("google_analytics", second);

        consent.set(true);
        expect(first).not.toHaveBeenCalled();
        expect(second).toHaveBeenCalledTimes(1);
    });

    test("pages hear about the choice", () => {
        const consent = load("Europe/Rome");
        const heard = vi.fn();
        window.addEventListener("minmatar-analytics-consent", heard);
        consent.set(true);
        window.removeEventListener("minmatar-analytics-consent", heard);
        expect(heard.mock.calls[0][0].detail).toEqual({ granted: true });
    });
});
