import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, test, vi } from "vitest";
import {
  TOOLTIP_TARGET,
  bind_swap_init,
  bind_tooltip_delegate,
  guard_detached_swap,
  init_swapped_alpine,
  type SwapInitWindow,
} from "@helpers/swap_init";

function fake_window(extra: Partial<SwapInitWindow> = {}): SwapInitWindow {
  return { document, ...extra } as SwapInitWindow;
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("init_swapped_alpine", () => {
  test("initialises a connected swap target", () => {
    const initTree = vi.fn();
    const target = document.createElement("div");
    document.body.appendChild(target);

    expect(init_swapped_alpine(fake_window({ Alpine: { initTree } }), target)).toBe(true);
    expect(initTree).toHaveBeenCalledWith(target);
  });

  test("leaves a detached (outerHTML-replaced) target to Alpine's observer", () => {
    const initTree = vi.fn();
    const detached = document.createElement("div");

    expect(init_swapped_alpine(fake_window({ Alpine: { initTree } }), detached)).toBe(false);
    expect(initTree).not.toHaveBeenCalled();
  });

  test("does nothing before Alpine has loaded", () => {
    const target = document.createElement("div");
    document.body.appendChild(target);
    expect(init_swapped_alpine(fake_window(), target)).toBe(false);
  });
});

function before_swap(target: Element) {
  const detail = { shouldSwap: true, target };
  target.dispatchEvent(new CustomEvent("htmx:beforeSwap", { detail }));
  return detail;
}

describe("guard_detached_swap", () => {
  test("drops a swap whose target left the document mid-request", () => {
    const poll = document.createElement("div");
    document.body.appendChild(poll);
    expect(guard_detached_swap(poll)).toBe(true);

    poll.replaceWith(document.createElement("div"));

    expect(before_swap(poll).shouldSwap).toBe(false);
  });

  test("keeps a swap into a target that is still in the document", () => {
    const target = document.createElement("div");
    document.body.appendChild(target);
    guard_detached_swap(target);

    expect(before_swap(target).shouldSwap).toBe(true);
  });

  test("guards each element once and ignores a missing target", () => {
    const target = document.createElement("div");
    expect(guard_detached_swap(target)).toBe(true);
    expect(guard_detached_swap(target)).toBe(false);
    expect(guard_detached_swap(null)).toBe(false);
  });

  test("bind_swap_init guards the target of every htmx request", () => {
    const win = fake_window({ tippy: { delegate: vi.fn() } }) as SwapInitWindow;
    bind_swap_init(win);
    const poll = document.createElement("div");
    document.body.appendChild(poll);
    poll.dispatchEvent(
      new CustomEvent("htmx:beforeRequest", { bubbles: true, detail: { target: poll } }),
    );

    poll.remove();

    expect(before_swap(poll).shouldSwap).toBe(false);
  });
});

describe("bind_tooltip_delegate", () => {
  test("delegates once from <html> with the shared options and skips empty content", () => {
    const delegate = vi.fn();
    const win = fake_window({ tippy: { delegate }, tippy_options: { arrow: true } });

    expect(bind_tooltip_delegate(win)).toBe(true);
    expect(bind_tooltip_delegate(win)).toBe(true);

    expect(delegate).toHaveBeenCalledTimes(1);
    expect(delegate).toHaveBeenCalledWith(document.documentElement, {
      arrow: true,
      target: TOOLTIP_TARGET,
      onShow: expect.any(Function),
    });

    document.body.innerHTML =
      '<span id="a" data-tippy-content="Why"></span><span id="b" data-tippy-content=""></span>';
    expect(
      Array.from(document.querySelectorAll(TOOLTIP_TARGET), (el) => el.id),
    ).toEqual(["a"]);
  });

  test("reads the attribute at show time, cancels when emptied, and chains the shared onShow", () => {
    const delegate = vi.fn();
    const shared = vi.fn();
    bind_tooltip_delegate(
      fake_window({ tippy: { delegate }, tippy_options: { onShow: shared } }),
    );
    const on_show = delegate.mock.calls[0][1].onShow;

    const reference = document.createElement("span");
    reference.setAttribute("data-tippy-content", "Second");
    const instance = { reference, props: { content: "First" }, setContent: vi.fn() };

    on_show(instance);
    expect(instance.setContent).toHaveBeenCalledWith("Second");
    expect(shared).toHaveBeenCalledWith(instance);

    instance.setContent.mockClear();
    instance.props.content = "Second";
    on_show(instance);
    expect(instance.setContent).not.toHaveBeenCalled();

    reference.setAttribute("data-tippy-content", "");
    shared.mockClear();
    expect(on_show(instance)).toBe(false);
    expect(shared).not.toHaveBeenCalled();
  });

  test("waits for tippy to load", () => {
    expect(bind_tooltip_delegate(fake_window())).toBe(false);
  });
});

describe("bind_swap_init", () => {
  test("binds one afterSwap listener per window and never calls htmx.process", () => {
    const initTree = vi.fn();
    const process = vi.fn();
    const win = fake_window({
      Alpine: { initTree },
      tippy: { delegate: vi.fn() },
    }) as SwapInitWindow & { htmx: { process: typeof process } };
    win.htmx = { process };

    bind_swap_init(win);
    bind_swap_init(win);

    const slot = document.createElement("div");
    document.body.appendChild(slot);
    document.dispatchEvent(new CustomEvent("htmx:afterSwap", { detail: { target: slot } }));

    expect(initTree).toHaveBeenCalledTimes(1);
    expect(process).not.toHaveBeenCalled();
  });
});

describe("scripts in swapped-in content", () => {
  test("are left to htmx, also nested ones; the page's own scripts are not", () => {
    bind_swap_init(fake_window());
    document.body.innerHTML = '<script id="page"></script><script id="top"></script><div><script id="nested"></script></div>';
    const by_id = (id: string) => document.getElementById(id)!;

    for (const swapped of [by_id("top"), document.querySelector("div")!])
      swapped.dispatchEvent(new CustomEvent("htmx:afterSwap", { bubbles: true, detail: { target: document.body } }));

    expect(by_id("top").dataset.astroExec).toBe("");
    expect(by_id("nested").dataset.astroExec).toBe("");
    expect(by_id("page").dataset.astroExec).toBeUndefined();
  });

  test("are not run once htmx takes them out; other elements stay as they are", () => {
    bind_swap_init(fake_window());
    document.body.innerHTML = '<a type="a"></a><script type="module"></script><script type="module"></script>';
    const link = document.querySelector("a")!;
    const [removed, kept] = document.querySelectorAll("script");

    for (const element of [link, removed])
      element.dispatchEvent(new CustomEvent("htmx:beforeCleanupElement", { bubbles: true }));

    expect(removed.type).toBe("text/removed");
    expect(kept.type).toBe("module");
    expect(link.getAttribute("type")).toBe("a");
  });
});

// The per-page re-init scripts and the init_tooltips prop this replaced must
// not creep back in.
describe("one swap re-initialiser", () => {
  const src = join(dirname(fileURLToPath(import.meta.url)), "../../src");

  function astro_files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) return astro_files(path);
      return name.endsWith(".astro") ? [path] : [];
    });
  }

  const files = astro_files(src).map((path) => ({
    path: path.slice(src.length + 1),
    text: readFileSync(path, "utf8"),
  }));

  test("no component takes an init_tooltips prop", () => {
    expect(files.filter((f) => /\binit_tooltips?\b/.test(f.text)).map((f) => f.path)).toEqual([]);
  });

  test("no inline hx-on re-init and no minmatar_after_*_swap hooks", () => {
    expect(
      files
        .filter((f) => /hx-on="htmx:afterSwap|minmatar_after_(outer|inner)_html_swap/.test(f.text))
        .map((f) => f.path),
    ).toEqual([]);
  });

  test("htmx:afterSwap listeners stay limited to feature logic that is not re-initialisation", () => {
    const listeners = files
      .filter((f) => f.text.includes("'htmx:afterSwap'"))
      .map((f) => f.path)
      .sort();

    expect(listeners).toEqual([
      // Ends its loading state and reads the loaded title; no re-init.
      "components/blocks/ContentViewer.astro",
      // Puts the cursor back in the allocation input after a save; no re-init.
      "components/blocks/FittingBuyOrderTool.astro",
      // Ends its loading state; no re-init.
      "components/blocks/FittingView.astro",
      "components/blocks/industry/guide-order-summary/OpenOrdersProfitSummary.astro",
    ]);
  });
});
