/**
 * The site's one confirmation that something is done (`Toast`, rendered once by Viewport).
 *
 * From a partial, set `HX-Trigger` to `toast_trigger(message)`; from Alpine,
 * `$dispatch(TOAST_EVENT, message)`. Something that failed in a form is said in
 * the form, and something that needs a decision is a dialog
 * (docs/frontend-design.md, "Toasts").
 */
export const TOAST_EVENT = 'toast:show'
/** Sent once the last toast has gone, for what waits for the same place on the screen. */
export const TOASTS_GONE_EVENT = 'toast:gone'
/** How long a toast stays when nobody closes it, points at it or focuses it. */
export const TOAST_SECONDS = 5
export const MAX_TOASTS = 2
export const MAX_TOAST_PORTRAITS = 3

export interface ToastMessage {
    /** A few words: "3 invited". */
    text:       string;
    /** `failed` is red and stays until it is closed. */
    tone?:      'done' | 'failed';
    link?:      { label: string; href: string };
    /** Up to three portrait URLs. */
    portraits?: string[];
}

export interface ShownToast extends ToastMessage {
    id: number;
}

/** The toasts on screen once `next` arrives, newest last. One that failed outlasts one that is done. */
export function add_toast(shown: ShownToast[], next: ShownToast): ShownToast[] {
    const toasts = [...shown]
    while (toasts.length >= MAX_TOASTS) {
        const done = toasts.findIndex((toast) => toast.tone !== 'failed')
        toasts.splice(Math.max(done, 0), 1)
    }
    return [...toasts, next]
}

/** An `HX-Trigger` value that shows `message`, with any other events. Headers are ASCII, so everything else is escaped. */
export function toast_trigger(message: ToastMessage, events: Record<string, unknown> = {}): string {
    return hx_trigger({ ...events, [TOAST_EVENT]: message })
}

export function hx_trigger(events: Record<string, unknown>): string {
    return JSON.stringify(events)
        .replace(/[\u007f-\uffff]/g, (char) => `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`)
}

/** A partial's answer that swaps nothing: the page only hears the events. */
export const only_trigger = (trigger: string) =>
    new Response('', { status: 200, headers: { 'HX-Trigger': trigger, 'HX-Reswap': 'none' } })
