/**
 * Astro's ClientRouter owns the browser history; htmx only updates the URL.
 *
 * htmx 1.9 has its own history support: before an `hx-push-url` /
 * `HX-Push-Url` / `HX-Replace-Url` update it saves `<body>`'s HTML to
 * localStorage and marks the entry `{ htmx: true }`, and on Back to such an
 * entry it writes that saved HTML back into `<body>`. That HTML is what Alpine
 * rendered (x-for rows, x-teleport panels, the dialogs of the page it came
 * from), not the server markup, so Alpine's MutationObserver initialises it
 * without the scope it was rendered in: `item`, `expanded`, `more_hidden`,
 * `alert_dialog_open`, ... "is not defined" (#3594). The ClientRouter handles
 * the same popstate too and swaps in the real page a moment later.
 *
 * So htmx's history is off (`HTMX_HISTORY_CONFIG`, read from the
 * `htmx-config` meta tag), and the URL htmx would have pushed or replaced is
 * written here with the state the ClientRouter keeps on its own entries. Back
 * and Forward then go through the ClientRouter like any other navigation: it
 * fetches the page and swaps it in.
 */

/** htmx config: no history entries or localStorage snapshots of its own. */
export const HTMX_HISTORY_CONFIG = {
    historyEnabled:   false,
    historyCacheSize: 0,
}

/** The state the ClientRouter stores on a history entry. */
export interface RouterHistoryState {
    index:   number;
    scrollX: number;
    scrollY: number;
    [key: string]: unknown;
}

/** Whether the ClientRouter wrote this entry's state (it ignores a popstate to any other entry). */
export const is_router_state = (state: unknown): boolean =>
    typeof (state as { index?: unknown } | null)?.index === 'number'

const current_index = (state: unknown): number => {
    const index = (state as { index?: unknown } | null)?.index
    return typeof index === 'number' ? index : 0
}

/** State for a new entry after the current one, as the ClientRouter's own push writes it. */
export function pushed_history_state(state: unknown, scroll_x: number, scroll_y: number): RouterHistoryState {
    return { index: current_index(state) + 1, scrollX: scroll_x, scrollY: scroll_y }
}

/** The current entry's state with a new URL: it keeps its index (and anything else the router stored). */
export function replaced_history_state(state: unknown, scroll_x: number, scroll_y: number): RouterHistoryState {
    const stored = state && typeof state === 'object' ? state as Record<string, unknown> : {}
    return { ...stored, index: current_index(state), scrollX: scroll_x, scrollY: scroll_y }
}

export interface HtmxHistoryWindow {
    document: Document;
    history:  Pick<History, 'state' | 'pushState' | 'replaceState'>;
    scrollX:  number;
    scrollY:  number;
    __minmatar_htmx_history_bound?: boolean;
}

const event_path = (event: Event): string | null => {
    const path = (event as CustomEvent).detail?.path
    return typeof path === 'string' && path ? path : null
}

/** Write the URLs htmx would have put in the history, as ClientRouter entries. */
export function bind_htmx_history(win: HtmxHistoryWindow) {
    if (win.__minmatar_htmx_history_bound)
        return
    win.__minmatar_htmx_history_bound = true

    win.document.addEventListener('htmx:pushedIntoHistory', (event: Event) => {
        const path = event_path(event)
        if (!path)
            return
        const state = win.history.state
        // Back to an entry with no router state (SectionTabs writes `null`) is ignored by the
        // ClientRouter, so give the current entry router state first, as htmx did with `{ htmx: true }`.
        if (!is_router_state(state))
            win.history.replaceState(replaced_history_state(state, win.scrollX, win.scrollY), '')
        win.history.pushState(pushed_history_state(state, win.scrollX, win.scrollY), '', path)
    })

    win.document.addEventListener('htmx:replacedInHistory', (event: Event) => {
        const path = event_path(event)
        if (path)
            win.history.replaceState(replaced_history_state(win.history.state, win.scrollX, win.scrollY), '', path)
    })
}
