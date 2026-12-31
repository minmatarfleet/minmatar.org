/**
 * What a pop-up (Dialog) needs from the page: its title in the bar beside the X,
 * on every screen, and room for the keyboard when it is a drawer on a phone.
 *
 * The title is the first heading of the content, wherever a caller put it: the
 * `header` slot, the content, or a partial htmx loads later. The bar repeats its
 * words and the heading itself is hidden. A dialog with no heading passes
 * `dialog_title`; `data-dialog-title` picks another element than the first heading.
 */
const IN_BAR = 'data-in-dialog-bar'
const HIDDEN = '[hidden], [style*="display: none"]'

/** The words a reader sees: not a label for screen readers, and a space between two parts drawn side by side. */
function text_of(element:Element):string {
    const words:string[] = []
    const read = (node:Node) => {
        if (node.nodeType === Node.TEXT_NODE) words.push(node.textContent ?? '')
        else if (node instanceof Element && !node.matches('.visually-hidden, .sr-only, svg')) node.childNodes.forEach(read)
    }
    read(element)
    return words.join(' ').replace(/\s+/g, ' ').trim()
}

/** The heading that names the dialog: the first with words that isn't hidden by the page itself. */
export function find_dialog_title(dialog:Element):Element | null {
    const usable = (element:Element) => !element.closest('.dialog-bar') && !element.closest(HIDDEN) && text_of(element) !== ''
    return [...dialog.querySelectorAll('[data-dialog-title]')].find(usable)
        ?? [...dialog.querySelectorAll('h1, h2, h3, h4')].find(usable)
        ?? null
}

/** The heading, or the wrapper that holds nothing else, so no gap is left where it was. */
function title_box(title:Element, dialog:Element):Element {
    let box = title
    while (
        box.parentElement
        && box.parentElement !== dialog
        && !box.parentElement.matches('.wrapper, form')
        && box.parentElement.children.length === 1
        && text_of(box.parentElement) === text_of(box)
    ) box = box.parentElement
    return box
}

/** Puts the dialog's title in its bar. A `dialog_title` is there already and stays when no heading is found. */
export function sync_dialog_title(dialog:Element) {
    const slot = dialog.querySelector<HTMLElement>('.dialog-bar__title')
    if (!slot) return

    const title = find_dialog_title(dialog)
    const box = title && !slot.dataset.title ? title_box(title, dialog) : null

    dialog.querySelectorAll(`[${IN_BAR}]`).forEach((old) => { if (old !== box) old.removeAttribute(IN_BAR) })
    if (box && !box.hasAttribute(IN_BAR)) box.setAttribute(IN_BAR, '')

    const words = slot.dataset.title || (title ? text_of(title) : '')
    if (slot.textContent !== words) slot.textContent = words
}

const watched = new WeakSet<Element>()

/** Sent as a dialog opens, for what would otherwise stand over its buttons (Toast). */
export const DIALOG_OPENED_EVENT = 'dialog:opened'

/** Keeps the bar's title right while the dialog is open. Called once per dialog, from its bar. */
export function watch_dialog(bar:Element) {
    const dialog = bar.closest('.dialog')
    if (!dialog || watched.has(dialog)) return
    watched.add(dialog)

    let watching = false
    const content = new MutationObserver(() => sync_dialog_title(dialog))
    const opened = () => {
        const active = dialog.classList.contains('open')
        if (active === watching) return
        watching = active
        if (!active) return content.disconnect()
        window.dispatchEvent(new CustomEvent(DIALOG_OPENED_EVENT))
        sync_dialog_title(dialog)
        content.observe(dialog, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['style', 'hidden'] })
    }
    new MutationObserver(opened).observe(dialog, { attributes: true, attributeFilter: ['class'] })
    opened()
}

/** How much of the bottom of the window the keyboard covers. A pinch zoom also shrinks the visible part, and isn't one. */
export const keyboard_height = (window_height:number, visible:{ height:number, offsetTop:number, scale:number }) =>
    visible.scale > 1.01 ? 0 : Math.max(0, Math.round(window_height - visible.height - visible.offsetTop))

/** Drawers sit on `--keyboard-height`, so the button stays above the keyboard. */
export function watch_keyboard() {
    const visible = window.visualViewport
    if (!visible) return
    const update = () => document.documentElement.style.setProperty('--keyboard-height', `${keyboard_height(window.innerHeight, visible)}px`)
    visible.addEventListener('resize', update)
    visible.addEventListener('scroll', update)
}

/** Focuses a field of a dialog that is just opening: until its first frame it is hidden, and a hidden field takes no focus. */
export function focus_in_dialog(field:HTMLElement | null, frames = 30) {
    if (!field) return
    field.focus()
    if (document.activeElement !== field && frames > 0) requestAnimationFrame(() => focus_in_dialog(field, frames - 1))
}

declare global {
    interface Window {
        focus_in_dialog?: typeof focus_in_dialog
        watch_dialog?: typeof watch_dialog
    }
}

/** Once per page load: the dialogs Alpine set up before this module ran. Later ones call `watch_dialog` themselves. */
export function start_drawers() {
    if (window.watch_dialog) return
    window.watch_dialog = watch_dialog
    window.focus_in_dialog = focus_in_dialog
    watch_keyboard()
    document.querySelectorAll('.dialog-bar').forEach(watch_dialog)
}
