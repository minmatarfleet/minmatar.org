/**
 * How a page talks to the bottom bar (components/page/PageBar.astro), of which
 * every page has one. Two kinds of content reach it, as events on `window`:
 *
 * - `page-bar:page`: the page's own action. `PageHeading` sends it for the
 *   buttons beside the title, `PageFormButton` for a form's button.
 * - `page-bar:work`: unfinished work (unsaved changes, picked items), which
 *   takes the bar over until it is released.
 *
 * Both carry an `id`; the same id sent again replaces what it showed, and
 * `page-bar:release` with that id takes it away.
 */

export interface PageBarButton {
    label:  string
    run:    () => void
}

export interface PageBarPage {
    id:         string
    /** Where you are; desktop only. */
    title:      string
    /** One live fact, as text. */
    fact?:      string
    /** False while the page's own button is on the screen. */
    open:       boolean
    /** A button the bar draws itself. Without one it shows the header's own buttons, moved into it. */
    primary?:   PageBarButton
}

/** Work with its buttons: the bar draws them. */
interface PageBarDrawnWork {
    id:             string
    title:          string
    /** The yellow dot of unsaved changes. */
    dot?:           boolean
    primary:        PageBarButton
    secondary:      PageBarButton
}

/** Work that needs more than two buttons draws the whole bar itself, teleported into `PAGE_BAR_WORK`. */
interface PageBarOwnWork {
    id:             string
    own:            true
}

export type PageBarWork = PageBarDrawnWork | PageBarOwnWork

export const PAGE_BAR_ID = 'page-bar'
/** Where work with `own` puts its content: `<template x-teleport={PAGE_BAR_WORK}>`. Only shown while that work is. */
export const PAGE_BAR_WORK = '#page-bar-work'
/** Up to this width the page has its phone layout: the top bar, and the bottom bar always there. Same as PhoneMenu's. */
export const PAGE_BAR_PHONE = '(max-width: 890px)'

/**
 * Alpine members for a component that puts something in the bar. Events wait a
 * tick, because the bar initialises after the page's content does.
 */
export const page_bar_members = `
    bar_id: 'bar-' + Math.random().toString(36).slice(2),
    /* No bar on this page, or inside a dialog, which covers it: the component shows its own buttons. */
    bar_reachable() {
        return Boolean(document.getElementById('${PAGE_BAR_ID}')) && !this.$root.closest('[role=dialog], .modal')
    },
    bar_send(name, detail = {}) {
        const { $root: root, bar_id: id } = this
        this.$nextTick(() => {
            /* Swapped out in the meantime: only its release still counts. */
            if (name !== 'release' && !root.isConnected) return
            window.dispatchEvent(new CustomEvent('page-bar:' + name, { detail: { id, ...detail } }))
        })
    },
    bar_release() {
        this.bar_send('release')
    },
`
