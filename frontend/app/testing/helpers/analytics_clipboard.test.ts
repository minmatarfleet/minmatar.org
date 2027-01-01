import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

// public/js scripts are plain globals loaded by FooterScripts; load them the same way.
const load = (file: string) => (0, eval)(readFileSync(resolve(__dirname, "../../public/js", file), "utf8"));

// Loaded at runtime from public/js/clipboard.js, so call it through the global object.
const copy = (element_id: string, said: string, source?: string) =>
    (globalThis as any).copyFitToClipboard(element_id, said, source);

// What a page's Toast adds (helpers/toast.ts).
let copy_text: ReturnType<typeof vi.fn<(text: string, said: string) => Promise<boolean>>>;

beforeEach(() => {
    load("analytics.js");
    load("clipboard.js");
    document.body.innerHTML = '<textarea id="fit">[Rifter, Rifter]</textarea>';
    copy_text = vi.fn(async () => true);
    window.copy_text = copy_text;
});

afterEach(() => {
    delete (window as any).posthog;
    delete window.copy_text;
});

test("copy works and nothing throws when PostHog is absent", () => {
    expect(() => window.capture_event?.("anything", { a: 1 })).not.toThrow();
    expect(() => copy("fit", "Rifter copied", "fitting")).not.toThrow();
    expect(copy_text).toHaveBeenCalledWith("[Rifter, Rifter]", "Rifter copied");
});

test("a tagged fitting copy sends fitting_copied with only the source", () => {
    const capture = vi.fn();
    (window as any).posthog = { capture };
    copy("fit", "Rifter copied", "fitting");
    expect(copy_text).toHaveBeenCalledWith("[Rifter, Rifter]", "Rifter copied");
    expect(capture).toHaveBeenCalledWith("fitting_copied", { source: "fitting" }, undefined);
});

test("an untagged copy sends nothing", () => {
    const capture = vi.fn();
    (window as any).posthog = { capture };
    copy("fit", "Rifter copied");
    expect(copy_text).toHaveBeenCalled();
    expect(capture).not.toHaveBeenCalled();
});

test("a failing PostHog capture never breaks the copy", () => {
    (window as any).posthog = { capture: () => { throw new Error("blocked"); } };
    expect(() => copy("fit", "Rifter copied", "fitting")).not.toThrow();
    expect(copy_text).toHaveBeenCalledWith("[Rifter, Rifter]", "Rifter copied");
});
