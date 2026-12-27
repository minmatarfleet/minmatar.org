/**
 * Sections that are folded or tabbed on phones (docs/design/phone-page-previews).
 *
 * A fold is `[data-fold]` (a section) holding a `[data-fold-button]` and a
 * `[data-fold-body]`; styles/components/_phone-fold.scss closes it under 48rem
 * and shows it whole above. Inside a `[data-fold-group]` one is open at a time.
 *
 * `reveal_section` is how a link to a section works when that section may be
 * in a closed row or another tab. The phone copy of a section names the ids it
 * stands for in `data-section`.
 */

const VIEWER_BODY = '.content-viewer__body'

const is_shown = (element:Element) => element.getClientRects().length > 0
const button_of = (fold:Element) => fold.querySelector<HTMLElement>('[data-fold-button]')

export const fold_is_open = (fold:Element) => fold.classList.contains('is-open')

export function set_fold(fold:Element, open:boolean) {
    if (open) {
        const group = fold.closest('[data-fold-group]')
        group?.querySelectorAll('[data-fold].is-open').forEach((other) => { if (other !== fold) set_fold(other, false) })
    }
    fold.classList.toggle('is-open', open)
    button_of(fold)?.setAttribute('aria-expanded', String(open))
    fold.dispatchEvent(new CustomEvent('fold:toggle', { bubbles: true, detail: { open } }))
}

/** Opens or closes a row, keeping it where the reader tapped it when another one closes above. */
export function toggle_fold(fold:Element) {
    const before = fold.getBoundingClientRect().top
    set_fold(fold, !fold_is_open(fold))
    const moved = fold.getBoundingClientRect().top - before
    if (moved) (fold.closest(VIEWER_BODY) ?? window).scrollBy(0, moved)
}

/** Opens the tab, details and row a section is in. */
function open_around(section:Element, root:ParentNode) {
    const panel = section.closest('[role="tabpanel"]')
    if (panel?.hasAttribute('hidden')) root.querySelector<HTMLElement>(`[role="tab"][aria-controls="${CSS.escape(panel.id)}"]`)?.click()
    section.closest('details')?.setAttribute('open', '')
    const fold = section.closest('[data-fold]')
    if (fold && !fold_is_open(fold)) set_fold(fold, true)
}

/** Shows the section with this id and scrolls to it. False when the page has none. */
export function reveal_section(root:ParentNode, id:string):boolean {
    if (!id) return false
    const own = root.querySelector(`#${CSS.escape(id)}`)
    const phone_copy = root.querySelector(`[data-section~="${CSS.escape(id)}"]`)
    const target = own && is_shown(own) ? own : phone_copy ?? own
    if (!target) return false
    open_around(target, root)
    // A tab shows its panel on Alpine's next tick.
    requestAnimationFrame(() => target.scrollIntoView({ block: 'start' }))
    return true
}

declare global {
    interface Window {
        reveal_section?: typeof reveal_section
    }
}

/** Once per browser page: rows open on a press, and links to a section reach it. */
export function start_page_sections() {
    if (window.reveal_section) return
    window.reveal_section = reveal_section

    document.addEventListener('click', (event) => {
        const pressed = event.target as Element | null
        const fold = pressed?.closest?.('[data-fold-button]')?.closest('[data-fold]')
        if (fold) return toggle_fold(fold)
        // ContentViewer follows the links inside it.
        const link = pressed?.closest?.('a[href^="#"]')
        if (link && !link.closest(VIEWER_BODY)) reveal_folded(link.getAttribute('href')!)
    })
    const from_address = () => reveal_folded(location.hash)
    window.addEventListener('hashchange', from_address)
    document.addEventListener('astro:page-load', from_address)
    from_address()
}

/** On a page, the browser scrolls to a section itself, unless a phone has it folded or in a tab. */
function reveal_folded(hash:string) {
    let id = ''
    try { id = decodeURIComponent(hash.slice(1)) } catch { return }
    if (!id) return
    const selector = CSS.escape(id)
    if (document.querySelector(`[data-fold]#${selector}, [data-section~="${selector}"]`)) reveal_section(document, id)
}
