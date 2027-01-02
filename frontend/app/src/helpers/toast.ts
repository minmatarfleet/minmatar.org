/**
 * The site's one confirmation that something is done (`Toast`, rendered once by Viewport).
 *
 * From a partial, set `HX-Trigger` to `toast_trigger(message)`; from Alpine,
 * `$dispatch(TOAST_EVENT, message)`. Something that failed in a form is said in
 * the form, and something that needs a decision is a dialog
 * (docs/frontend-design.md, "Toasts").
 */
import type { AstroCookies } from 'astro'

import { number_thousand_separator } from '@helpers/numbers'

export const TOAST_EVENT = 'toast:show'
/** Sent once the last toast has gone, for what waits for the same place on the screen. */
export const TOASTS_GONE_EVENT = 'toast:gone'
/** How long a toast stays when nobody closes it, points at it or focuses it. */
export const TOAST_SECONDS = 5
export const MAX_TOASTS = 2
export const MAX_TOAST_PORTRAITS = 3

/** A button in a toast. Pressing it closes the toast. */
export type ToastAction = { label: string } & (
    /** What the page does: Try again. It can't be sent in a header or reach the next page. */
    | { run: () => unknown }
    /** What is posted: Undo. `failed` is what the toast says when that doesn't work. Its answer says what was done. */
    | { url: string; values?: Record<string, string>; failed: string }
    /** From a partial: sends the request it answers again. */
    | { repeat: true }
)

export type ToastMessage = {
    /** A few words in the past tense that name the thing, with no full stop: "Pricing saved", "3 invited". */
    text:       string;
    /** `failed` is red and stays until it is closed. */
    tone?:      'done' | 'failed';
    /** Up to three portrait URLs, in place of the tick. */
    portraits?: string[];
    /** A toast takes the place of the one on screen with the same key. */
    key?:       string;
} & (
    /** One next step: a link or a button, never both. */
    | { link?: { label: string; href: string }; action?: never }
    | { link?: never; action?: ToastAction }
)

export type ShownToast = ToastMessage & {
    id:         number;
    /** When it leaves by itself. None while it is pointed at, or when it failed. */
    leaves_at?: number | null;
}

/**
 * The toasts on screen once `next` arrives, newest last. One that failed outlasts one that is done. The same words
 * again take the place of the last ones: a form saved twice says so once.
 */
export function add_toast(shown: ShownToast[], next: ShownToast): ShownToast[] {
    const toasts = shown.filter((toast) => next.key ? toast.key !== next.key : toast.text !== next.text || (toast.tone ?? 'done') !== (next.tone ?? 'done'))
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

/** A toast in the backend's own words, which are sentences: toasts have no full stop. */
export const told = (text: string): ToastMessage => ({ text: text.trim().replace(/\.$/, '') })

interface FormStatus { kind: 'success' | 'error'; message: string }

/** A form's answer: what worked goes in a toast, what went wrong stays in the form. Returns what the form still shows. */
export function form_status<Status extends FormStatus>(headers: Headers, status: Status | null | undefined): Status | null {
    if (status?.kind !== 'success') return status ?? null
    headers.set('HX-Trigger', toast_trigger({ text: status.message }))
    return null
}

/** The backend understood and said no: asking again gives the same answer. */
const REFUSED = [400, 403, 404, 409, 422]

/** Why the backend refused, in its own words, when it gave any. */
function refusal(error: unknown): string | null {
    if (!(error instanceof Error) || !REFUSED.includes(Number(error.cause))) return null
    const reason = error.message.replace(/^Error [^:]*: /, '').trim()
    return !reason || reason.startsWith('HTTP error!') ? null : reason
}

/**
 * A partial's answer when what was asked didn't work: "The fleet wasn't cancelled", with Try again. When the backend
 * refused (`error`), it says why instead, as trying again can't help.
 */
export function failed_toast(t: (key: 'try_again') => string, text: string, error?: unknown): ToastMessage {
    const reason = refusal(error)
    return reason ?
        { text: `${text}. ${reason}`, tone: 'failed' } :
        { text, tone: 'failed', action: { label: t('try_again'), repeat: true } }
}

interface Htmx { ajax(verb: string, path: string, context: Record<string, unknown>): Promise<void> }

/** What htmx says about a request it has the answer to. */
export interface AnsweredRequest {
    target:        HTMLElement;
    requestConfig: { verb: string; path: string; parameters: Record<string, unknown>; elt?: HTMLElement };
    etc?:          { swapOverride?: string };
}

/**
 * Sends a request again as it was, and swaps its answer in the same place. `elt` is what sent it. Both may have been
 * swapped since; then the element with the same id takes the answer.
 */
export function repeat_request({ target, requestConfig, etc }: AnsweredRequest, elt: HTMLElement) {
    const { verb, path, parameters } = requestConfig
    // Read now: a confirm dialog's button loses its attributes once the dialog is closed.
    const swap = etc?.swapOverride ?? elt.closest('[hx-swap]')?.getAttribute('hx-swap') ?? 'innerHTML'
    return () => {
        const into = target.isConnected ? target : target.id ? document.getElementById(target.id) : null
        return (window as unknown as { htmx: Htmx }).htmx.ajax(verb, path, {
            source: elt.isConnected ? elt : undefined,
            target: into ?? document.body,
            swap: into ? swap : 'none',
            values: parameters,
        })
    }
}

/** "Amamake added": what was added, removed, saved, retired or restored, by its name. */
export const named = (t: (key: NamedKey) => string, key: NamedKey, name: string) => t(key).replace('{name}', () => name)
type NamedKey = 'added_named' | 'removed_named' | 'saved_named' | 'retired_named' | 'restored_named'

/** The Alpine expression (`x-init`) for what an address says when its page opens. `params` leave it, so a reload doesn't say it again. */
export const page_toast = (message: ToastMessage, params: string[]) => `
    const url = new URL(location.href)
    for (const param of ${JSON.stringify(params)}) url.searchParams.delete(param)
    history.replaceState(history.state, '', url)
    $nextTick(() => $dispatch('${TOAST_EVENT}', ${JSON.stringify(message)}))
`

/** A partial's answer that swaps nothing: the page only hears the events. */
export const only_trigger = (trigger: string) =>
    new Response('', { status: 200, headers: { 'HX-Trigger': trigger, 'HX-Reswap': 'none' } })

const CARRIED_KEY = 'toasts:carried'
/** A page that takes longer than this to open (a sign-in at EVE, say) no longer shows what was said before it. */
const CARRIED_FOR_MS = 30_000

interface CarriedToasts {
    at:     number;
    toasts: { message: ToastMessage; left: number }[];
}

/**
 * Keeps what is still on screen for the page that opens next, with the time each toast has left: an action that opens
 * another page says so there. One that failed belongs to the page it failed on.
 */
export function carry_toasts(shown: ShownToast[], now = Date.now()) {
    const toasts = shown
        .filter((toast) => toast.tone !== 'failed' && !(toast.action && 'run' in toast.action))
        .map(({ id, leaves_at, ...message }) => ({ message, left: leaves_at ? leaves_at - now : TOAST_SECONDS * 1000 }))
        .filter(({ left }) => left > 0)
    if (!toasts.length) return
    try {
        sessionStorage.setItem(CARRIED_KEY, JSON.stringify({ at: now, toasts } satisfies CarriedToasts))
    } catch { /* No storage: the next page opens without them. */ }
}

const COOKIE = 'toast'

/** Shows `text` on the page a form's POST redirects to. */
export function toast_after_redirect(cookies: AstroCookies, text: string) {
    cookies.set(COOKIE, text, { path: '/', maxAge: CARRIED_FOR_MS / 1000, sameSite: 'lax' })
}

/** What the server said before it redirected here. Given once. */
function redirected_toast(): CarriedToasts['toasts'] {
    const value = document.cookie.split('; ').find((cookie) => cookie.startsWith(`${COOKIE}=`))?.slice(COOKIE.length + 1)
    if (!value) return []
    document.cookie = `${COOKIE}=; path=/; max-age=0`
    try {
        return [{ message: { text: decodeURIComponent(value) }, left: TOAST_SECONDS * 1000 }]
    } catch { return [] }
}

/** What the page before this one still had on screen, and what the server said on the way. Given once. */
export const carried_toasts = (now = Date.now()) => [...stored_toasts(now), ...redirected_toast()]

function stored_toasts(now: number): CarriedToasts['toasts'] {
    try {
        const carried: CarriedToasts | null = JSON.parse(sessionStorage.getItem(CARRIED_KEY) ?? 'null')
        sessionStorage.removeItem(CARRIED_KEY)
        return carried && now - carried.at < CARRIED_FOR_MS ? carried.toasts : []
    } catch {
        return []
    }
}

/** The rows of buttons at the foot of a phone drawer, the same ones as `$actions` in styles/mixins/_drawer.scss. */
const DRAWER_FOOTS = '.dialog-actions, .manage-actions, .mentor-modal__actions, .membership-decision__foot, .dialog-base-actions, .fitting-view-content__bar'
/** An opened fit keeps its bar up to here; other pop-ups are drawers up to 48rem. */
const DRAWERS = '(max-width: 60rem)'
/** Room a drawer may leave under its buttons. */
const UNDER_FOOT = 24

/**
 * Where the toasts go now: inside the native dialog that is open, as that one covers the rest of the page and makes it
 * inert, or `home`. `lift` is how much of the bottom of a phone the open drawer's buttons take.
 */
export function toast_place(home: Element): { parent: Element; lift: number } {
    const native = [...document.querySelectorAll('dialog[open]')].at(-1)
    const drawer = native ?? [...document.querySelectorAll('.dialog.open')].at(-1)
    const parent = native ?? home
    if (!drawer || !window.matchMedia(DRAWERS).matches) return { parent, lift: 0 }
    const tops = [...drawer.querySelectorAll(DRAWER_FOOTS)]
        .map((foot) => foot.getBoundingClientRect())
        .filter(({ height, top, bottom }) => height > 0 && top < window.innerHeight && bottom >= window.innerHeight - UNDER_FOOT)
        .map(({ top }) => top)
    return { parent, lift: tops.length ? Math.round(window.innerHeight - Math.min(...tops)) : 0 }
}

/** "1 pilot added", "6 pilots added": `many` takes the number at `{n}`. */
export const counted = <Key extends string>(t: (key: Key) => string, n: number, one: Key, many: Key) =>
    n === 1 ? t(one) : t(many).replace('{n}', number_thousand_separator(n))

/** "AC Wolf copied". */
export const copied_named = (t: (key: string) => string, name: string) => t('copied_named').replace('{name}', () => name)

/** The Alpine expression that copies `text` and shows `said`. */
export const copy_expression = (text: string, said: string) => `copy_text(${JSON.stringify(text)}, ${JSON.stringify(said)})`

/** A copy takes the place of the last one. */
export const COPY_TOAST_KEY = 'copy'

/** Copies `text` and says so ("AC Wolf copied"), or that it didn't work, with Try again. */
export async function copy_text(text: string, said: string, labels: { failed: string; try_again: string }): Promise<boolean> {
    const show = (message: ToastMessage) =>
        window.dispatchEvent(new CustomEvent(TOAST_EVENT, { detail: { ...message, key: COPY_TOAST_KEY } }))
    try {
        await navigator.clipboard.writeText(text)
        show({ text: said })
        return true
    } catch {
        show({ text: labels.failed, tone: 'failed', action: { label: labels.try_again, run: () => copy_text(text, said, labels) } })
        return false
    }
}
