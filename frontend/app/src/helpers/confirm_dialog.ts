/**
 * The arguments of the site-wide ConfirmDialog (`show_confirm_dialog`) and of
 * DestructiveConfirm, checked where they are built.
 *
 * A confirmation names its buttons with verbs (`accept_label`, `cancel_label`):
 * there is no Yes/No default. A destructive one also names the target and the
 * consequence (#3226).
 *
 * The same arguments open the dialog from Alpine (`show_confirm_dialog(args)`,
 * `show_destructive_confirm(args)`) and from htmx: `confirm_attributes()` and
 * `destructive_confirm_attributes()` return the attributes that make an hx-*
 * element ask first (they replace the browser's `hx-confirm`).
 */

export type ConfirmDialogMethod = 'get' | 'post' | 'put' | 'patch' | 'delete'

export interface ConfirmDialogHx {
    method?: ConfirmDialogMethod;
    url?: string | false;
    target?: string | false;
    swap?: string | false;
    vals?: unknown;
}

/** `show_confirm_dialog(args)`: a question with verb buttons. */
export interface ConfirmDialogArgs {
    title: string;
    /** The question's body (HTML). Name the target and what changes. */
    content?: string;
    /** The verb on the accept button: "Remove pilot", "Start fleet". */
    accept_label: string;
    /** The cancel button: "Keep pilot", "Cancel". */
    cancel_label: string;
    partial?: string;
    accept_disabled?: boolean;
    hx?: ConfirmDialogHx;
}

/** `show_destructive_confirm(args)` and `<DestructiveConfirm>`: an action that removes, ends or cannot be undone. */
export interface DestructiveConfirmArgs {
    /** A verb phrase, the accept button and the title: "Delete order", "Remove pilot". */
    action_label: string;
    /** What it acts on, by name: "Rifter Fleet", "Order #1234 (3 items)". */
    target: string;
    /** What happens: "Pilots will no longer see it in the doctrine list." */
    consequence: string;
    /** An ISK or item amount at stake, pre-formatted: "42.5M ISK". */
    amount?: string;
    /** How many things or people it touches. */
    affected_count?: number;
    /** What goes with it, one line each. */
    losses?: string[];
    /** The accept button stays disabled until this is typed (case and outer spaces ignored). */
    type_to_confirm?: string;
    /** Defaults to "Cancel". */
    cancel_label?: string;
    hx?: ConfirmDialogHx;
}

/** What `show_confirm_dialog` receives for a destructive confirmation. */
export interface DestructiveDialogArgs extends Omit<ConfirmDialogArgs, 'cancel_label'> {
    cancel_label?: string;
    danger: true;
    target: string;
    consequence: string;
    amount: string;
    affected_count: number | null;
    losses: string[];
    type_to_confirm: string;
}

export const CONFIRM_REQUIRED = ['title', 'accept_label', 'cancel_label'] as const
export const DESTRUCTIVE_REQUIRED = ['action_label', 'target', 'consequence'] as const

const blank = (value: unknown) => typeof value !== 'string' || value.trim() === ''

/** The required props that are missing or blank. */
export function missing_props(args: Record<string, unknown> | null | undefined, required: readonly string[]): string[] {
    return required.filter((name) => blank(args?.[name]))
}

function require_props(component: string, args: Record<string, unknown> | null | undefined, required: readonly string[]) {
    const missing = missing_props(args, required)
    if (missing.length)
        throw new Error(`${component} needs ${missing.join(', ')}: name the action with a verb, its target and what happens.`)
}

/** Checks a ConfirmDialog question; throws when a label or the title is missing. */
export function confirm_dialog_args(args: ConfirmDialogArgs): ConfirmDialogArgs {
    require_props('ConfirmDialog', args as unknown as Record<string, unknown>, CONFIRM_REQUIRED)
    return { ...args }
}

/** Turns DestructiveConfirm props into `show_confirm_dialog` arguments; throws when a required one is missing. */
export function destructive_dialog_args(args: DestructiveConfirmArgs): DestructiveDialogArgs {
    require_props('DestructiveConfirm', args as unknown as Record<string, unknown>, DESTRUCTIVE_REQUIRED)
    const count = Number(args.affected_count)
    const dialog: DestructiveDialogArgs = {
        title: args.action_label,
        accept_label: args.action_label,
        danger: true,
        target: args.target,
        consequence: args.consequence,
        amount: args.amount ?? '',
        affected_count: args.affected_count === undefined || args.affected_count === null || !Number.isFinite(count) ? null : count,
        losses: (args.losses ?? []).filter((line) => !blank(line)),
        type_to_confirm: (args.type_to_confirm ?? '').trim(),
    }
    if (!blank(args.cancel_label))
        dialog.cancel_label = args.cancel_label
    if (args.hx)
        dialog.hx = args.hx
    return dialog
}

/** The Alpine handler `htmx_confirm_attributes` binds; it lives on the page scope (AlpineScripts). */
export const HTMX_CONFIRM_HANDLER = 'confirm_htmx_request($event)'

/**
 * Attributes that make an hx-* element (a button, a form) open the site's
 * ConfirmDialog before its request, and send the request only on accept.
 * htmx fires `htmx:confirm` before every request; the handler cancels it,
 * asks, and re-issues it on accept.
 */
function htmx_confirm_attributes(dialog: Record<string, unknown>) {
    return {
        'data-confirm': JSON.stringify(dialog),
        'x-on:htmx:confirm': HTMX_CONFIRM_HANDLER,
    }
}

/** For a non-destructive hx-* action: ask with verb labels first. */
export function confirm_attributes(args: Omit<ConfirmDialogArgs, 'hx' | 'partial'>) {
    return htmx_confirm_attributes(confirm_dialog_args(args as ConfirmDialogArgs) as unknown as Record<string, unknown>)
}

/** For a destructive hx-* action: DestructiveConfirm's dialog first. */
export function destructive_confirm_attributes(args: Omit<DestructiveConfirmArgs, 'hx'>) {
    return htmx_confirm_attributes(destructive_dialog_args(args) as unknown as Record<string, unknown>)
}
