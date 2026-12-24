/**
 * One place that wires up content htmx swaps in, for every page.
 *
 * - Alpine: its MutationObserver already initialises added nodes, and
 *   `Alpine.initTree` skips nodes it has seen (`_x_marker`), so calling it on
 *   the swap target is idempotent. Doing it on `htmx:afterSwap` initialises the
 *   new markup before htmx settles it, the moment the old per-page scripts did.
 * - Tooltips: one tippy delegate on <html> creates a tooltip the first time a
 *   `[data-tippy-content]` element is hovered, focused or touched, unless it
 *   already has one. That covers partials, Alpine `x-teleport`/`x-for` copies
 *   and ClientRouter navigations without a per-component `x-init`.
 *
 * - Detached targets: a swap whose target left the document while the request
 *   was in flight (a 1s poll racing a form that replaced the same element, or
 *   a page navigation) is dropped. htmx 1.9 would otherwise crash in its
 *   outerHTML swap (`null.querySelector`). htmx fires `htmx:beforeSwap` on the
 *   target, which a detached node can't bubble to the document, so the guard
 *   listens on the target itself.
 *
 * - Scripts: htmx runs the scripts of a swap when it settles, 20ms later, and
 *   logs `null.insertBefore` for one that is gone by then. The slots that stay
 *   between pages (the portrait's warning count) lost theirs when a pilot
 *   clicked a link just as they came in. The ClientRouter puts a copy in place
 *   of every script it hasn't run, so swapped-in ones carry its "already run"
 *   mark; and a next swap takes the last one's out, so those get a type htmx
 *   doesn't run.
 *
 * Deliberately no `htmx.process`: htmx processes what it swaps in, and
 * re-processing a `hx-trigger="load"` element whose attributes changed fires
 * its request a second time.
 */

/** Elements that carry a tooltip; an empty attribute means "no tooltip". */
export const TOOLTIP_TARGET = '[data-tippy-content]:not([data-tippy-content=""])'

interface AlpineLike {
    initTree: (el: Element) => void;
}

type TippyDelegate = (root: Element, props: Record<string, unknown>) => unknown

interface TooltipInstance {
    reference: Element;
    props:     { content?: unknown };
    setContent: (content: string) => void;
}

/**
 * Read the tooltip text at show time. tippy reads `data-tippy-content` once,
 * when the tooltip is created, so an Alpine `x-bind:data-tippy-content` that
 * changes afterwards would keep showing the first text. An emptied attribute
 * means "no tooltip" and cancels the show. Everything else (placement, delay,
 * maxWidth, allowHTML) comes from the element's `data-tippy-*` attributes.
 */
export function refresh_tooltip_content(instance: TooltipInstance): false | undefined {
    const content = instance.reference.getAttribute('data-tippy-content')
    if (!content)
        return false
    if (content !== instance.props.content)
        instance.setContent(content)
}

export interface SwapInitWindow {
    document:                    Document;
    Alpine?:                     AlpineLike;
    tippy?:                      { delegate?: TippyDelegate };
    tippy_options?:              Record<string, unknown>;
    __minmatar_swap_init_bound?: boolean;
    __minmatar_tooltip_delegate?: boolean;
}

/** Initialise Alpine inside a swap target that is still in the document. */
export function init_swapped_alpine(win: SwapInitWindow, target: unknown) {
    const element = target as Element | null | undefined
    // An outerHTML swap detaches its target; Alpine's observer picks up the
    // replacement on its own.
    if (!element || !(element as Element).isConnected || !win.Alpine)
        return false

    win.Alpine.initTree(element)
    return true
}

/** Leave the scripts in swapped-in content to htmx: the ClientRouter skips scripts with this mark. */
export function claim_swapped_scripts(swapped: unknown) {
    const element = swapped as HTMLElement | null | undefined
    if (!element?.querySelectorAll)
        return

    const scripts = [...element.querySelectorAll('script')]
    if (element.tagName === 'SCRIPT')
        scripts.push(element as HTMLScriptElement)
    scripts.forEach((script) => { script.dataset.astroExec = '' })
}

/** Keep htmx from running a script it is taking out of the page. */
export function retire_removed_script(removed: unknown) {
    const element = removed as HTMLScriptElement | null | undefined
    if (element?.tagName === 'SCRIPT')
        element.type = 'text/removed'
}

const detached_guarded = new WeakSet<EventTarget>()

/** Cancel a swap into `target` if it has left the document by then. */
export function guard_detached_swap(target: unknown): boolean {
    const element = target as Element | null | undefined
    if (!element || typeof element.addEventListener !== 'function' || detached_guarded.has(element))
        return false

    detached_guarded.add(element)
    element.addEventListener('htmx:beforeSwap', (event: Event) => {
        const detail = (event as CustomEvent).detail
        if (!element.isConnected && detail)
            detail.shouldSwap = false
    })
    return true
}

/** Bind the tooltip delegate once tippy has loaded. Returns whether it is bound. */
export function bind_tooltip_delegate(win: SwapInitWindow): boolean {
    if (win.__minmatar_tooltip_delegate)
        return true

    const delegate = win.tippy?.delegate
    if (typeof delegate !== 'function')
        return false

    win.__minmatar_tooltip_delegate = true
    const options = win.tippy_options ?? {}
    const base_on_show = options.onShow as ((instance: TooltipInstance) => unknown) | undefined
    delegate(win.document.documentElement, {
        ...options,
        target: TOOLTIP_TARGET,
        onShow(instance: TooltipInstance) {
            if (refresh_tooltip_content(instance) === false)
                return false
            return base_on_show?.(instance)
        },
    })
    return true
}

export function bind_swap_init(win: SwapInitWindow) {
    if (win.__minmatar_swap_init_bound)
        return
    win.__minmatar_swap_init_bound = true

    const doc = win.document

    doc.addEventListener('htmx:beforeRequest', (event: Event) => {
        guard_detached_swap((event as CustomEvent).detail?.target)
    })

    doc.addEventListener('htmx:afterSwap', (event: Event) => {
        // htmx fires this on each element it swapped in; detail.target is what they were swapped into.
        claim_swapped_scripts(event.target)
        init_swapped_alpine(win, (event as CustomEvent).detail?.target)
    })

    // htmx fires this on every element it removes, just before it does.
    doc.addEventListener('htmx:beforeCleanupElement', (event: Event) => {
        retire_removed_script(event.target)
    })

    // tippy is a deferred CDN script; it has run by DOMContentLoaded.
    if (!bind_tooltip_delegate(win)) {
        if (doc.readyState === 'loading')
            doc.addEventListener('DOMContentLoaded', () => bind_tooltip_delegate(win), { once: true })
        else
            setTimeout(() => bind_tooltip_delegate(win))
    }
}
