import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, test, vi } from "vitest";
import {
  HTMX_HISTORY_CONFIG,
  bind_htmx_history,
  pushed_history_state,
  replaced_history_state,
  type HtmxHistoryWindow,
} from "@helpers/htmx_history";

const partials = join(dirname(fileURLToPath(import.meta.url)), "../../src/components/partials");

function fake_window(state: unknown = { index: 3, scrollX: 0, scrollY: 0 }) {
  const doc = document.implementation.createHTMLDocument("t");
  const history = {
    state,
    pushState: vi.fn(),
    replaceState: vi.fn(),
  };
  const win = { document: doc, history, scrollX: 0, scrollY: 120 } as unknown as HtmxHistoryWindow;
  return { win, doc, history };
}

const htmx_event = (doc: Document, name: string, path: unknown) =>
  doc.body.dispatchEvent(new CustomEvent(name, { bubbles: true, detail: { path } }));

describe("htmx history is off", () => {
  // htmx's own history writes an Alpine-rendered snapshot of <body> back into the page on Back,
  // which Alpine then initialises out of scope ("item / expanded / more_hidden is not defined").
  test.each(["HeadScripts.astro", "GuestsHeadScripts.astro"])("%s turns it off before htmx loads", (file) => {
    const source = readFileSync(join(partials, file), "utf8");
    const meta = source.indexOf('<meta name="htmx-config" content={JSON.stringify(HTMX_HISTORY_CONFIG)} />');
    const htmx = source.indexOf("htmx.org@1.9.10/dist/htmx.min.js");

    expect(meta).toBeGreaterThan(-1);
    expect(meta).toBeLessThan(htmx);
    expect(source).toContain("bind_htmx_history(window)");
  });

  test("no history entries and no localStorage snapshots", () => {
    expect(HTMX_HISTORY_CONFIG).toEqual({ historyEnabled: false, historyCacheSize: 0 });
  });
});

describe("history states", () => {
  test("a push follows the current ClientRouter entry", () => {
    expect(pushed_history_state({ index: 4, scrollX: 0, scrollY: 900 }, 0, 300)).toEqual({ index: 5, scrollX: 0, scrollY: 300 });
  });

  test("a push from an entry without router state starts after 0", () => {
    expect(pushed_history_state(null, 0, 0)).toEqual({ index: 1, scrollX: 0, scrollY: 0 });
    expect(pushed_history_state({ htmx: true }, 0, 0)).toEqual({ index: 1, scrollX: 0, scrollY: 0 });
  });

  test("a replace keeps the entry's index and what else the router stored", () => {
    expect(replaced_history_state({ index: 2, scrollX: 0, scrollY: 50, intraPage: true }, 0, 80))
      .toEqual({ index: 2, scrollX: 0, scrollY: 80, intraPage: true });
    expect(replaced_history_state(null, 0, 0)).toEqual({ index: 0, scrollX: 0, scrollY: 0 });
  });
});

describe("bind_htmx_history", () => {
  test("writes htmx's pushed URL as a ClientRouter entry", () => {
    const { win, doc, history } = fake_window();
    bind_htmx_history(win);

    htmx_event(doc, "htmx:pushedIntoHistory", "/alliance/corporations/rattini-tribe/settings/");

    expect(history.pushState).toHaveBeenCalledWith(
      { index: 4, scrollX: 0, scrollY: 120 },
      "",
      "/alliance/corporations/rattini-tribe/settings/",
    );
    // Never htmx's own `{ htmx: true }` marker, which makes htmx restore its snapshot on Back.
    expect(history.pushState.mock.calls[0][0]).not.toHaveProperty("htmx");
  });

  test("gives a current entry without router state one before pushing, so Back reaches the router", () => {
    // SectionTabs writes `#settings` with replaceState(null): the ClientRouter ignores a popstate to a null state.
    const { win, doc, history } = fake_window(null);
    bind_htmx_history(win);

    htmx_event(doc, "htmx:pushedIntoHistory", "/alliance/corporations/rattini-tribe/settings/discord/");

    expect(history.replaceState).toHaveBeenCalledWith({ index: 0, scrollX: 0, scrollY: 120 }, "");
    expect(history.pushState).toHaveBeenCalledWith(
      { index: 1, scrollX: 0, scrollY: 120 },
      "",
      "/alliance/corporations/rattini-tribe/settings/discord/",
    );
    expect(history.replaceState.mock.invocationCallOrder[0]).toBeLessThan(history.pushState.mock.invocationCallOrder[0]);
  });

  test("leaves a router entry alone before pushing", () => {
    const { win, doc, history } = fake_window();
    bind_htmx_history(win);

    htmx_event(doc, "htmx:pushedIntoHistory", "/fleets/");

    expect(history.replaceState).not.toHaveBeenCalled();
  });

  test("writes htmx's replaced URL on the current entry", () => {
    const { win, doc, history } = fake_window({ index: 7, scrollX: 0, scrollY: 0 });
    bind_htmx_history(win);

    htmx_event(doc, "htmx:replacedInHistory", "/campaigns/hek/battles/?page=2");

    expect(history.replaceState).toHaveBeenCalledWith({ index: 7, scrollX: 0, scrollY: 120 }, "", "/campaigns/hek/battles/?page=2");
    expect(history.pushState).not.toHaveBeenCalled();
  });

  test("ignores events without a path and binds once", () => {
    const { win, doc, history } = fake_window();
    bind_htmx_history(win);
    bind_htmx_history(win);

    htmx_event(doc, "htmx:pushedIntoHistory", "");
    htmx_event(doc, "htmx:pushedIntoHistory", undefined);
    expect(history.pushState).not.toHaveBeenCalled();

    htmx_event(doc, "htmx:pushedIntoHistory", "/fleets/");
    expect(history.pushState).toHaveBeenCalledTimes(1);
  });
});
