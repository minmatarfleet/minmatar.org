/**
 * Priority+ overflow for SectionTabs: which tabs leave the row for the
 * "More" menu.
 *
 * Tabs keep their order. The ones that fit next to the More button stay in
 * the row; the rest go into the menu. The active tab always stays in the row:
 * when it would overflow, it takes the place of the last tabs that fit.
 *
 * `widths` are the tabs' natural widths, `available` the row's width,
 * `more_width` the More button's width and `active` the index of the active
 * tab (-1 for none). Returns the indexes of the tabs that go into the menu.
 *
 * The function is embedded in the component's Alpine state as source text
 * (`String(section_tabs_overflow)`), so it must stay self-contained: no
 * imports, no outside variables.
 */
export function section_tabs_overflow(widths: number[], available: number, more_width: number, active: number): number[] {
    // Sub-pixel widths: half a pixel of slack keeps a tab that exactly fits.
    const slack = 0.5
    const total = widths.reduce((sum, width) => sum + width, 0)
    if (total <= available + slack) return []

    const room = available - more_width
    const shown: number[] = []
    let used = 0
    while (shown.length < widths.length && used + widths[shown.length] <= room + slack) {
        used += widths[shown.length]
        shown.push(shown.length)
    }

    if (active >= shown.length && active < widths.length) {
        while (shown.length > 0 && used + widths[active] > room + slack) {
            used -= widths[shown.pop() as number]
        }
        shown.push(active)
    }

    return widths.map((_, index) => index).filter((index) => !shown.includes(index))
}

/**
 * The Alpine members that run the overflow: measure the tabs, ask
 * `section_tabs_overflow` which ones overflow, and put them in `more_hidden`
 * (tab ids). Recomputed on resize (ResizeObserver on the tab bar), once the web
 * fonts load, and when the active tab changes. `active` is a JS expression for the active tab id.
 */
export const section_tabs_overflow_members = (active: string) => `
    more_hidden: [],
    more_ready: false,
    more_seen: -1,
    more_observer: null,
    more_start() {
        const bar = this.$refs.tab_bar
        if (!bar || typeof ResizeObserver === 'undefined') return
        this.more_observer = new ResizeObserver(() => {
            const width = bar.getBoundingClientRect().width
            if (width === this.more_seen) return
            this.more_seen = width
            this.more_fit()
        })
        this.more_observer.observe(bar)
        document.fonts?.ready.then(() => this.more_fit())
    },
    destroy() {
        this.more_observer?.disconnect()
    },
    more_fit() {
        const bar = this.$refs.tab_bar
        // Only once more_start() runs: variants without a More menu keep every tab.
        if (!bar || !this.more_observer) return
        const available = bar.getBoundingClientRect().width
        // Hidden (e.g. inside a closed panel): wait for the next resize.
        if (!available) return
        const tabs = Array.from(bar.querySelectorAll('.section-tab[data-tab]'))
        const more = bar.querySelector('.section-tabs-more')
        bar.classList.add('is-measuring')
        const widths = tabs.map((el) => el.getBoundingClientRect().width)
        const more_width = more ? more.getBoundingClientRect().width : 0
        bar.classList.remove('is-measuring')
        const ids = tabs.map((el) => el.dataset.tab)
        const overflow = (${String(section_tabs_overflow)})
        this.more_hidden = overflow(widths, available, more_width, ids.indexOf(${active})).map((index) => ids[index])
        this.more_ready = true
    },
    // The flag (attention or live) of the first tab in the menu that has one, shown on the More button.
    more_flag(flags) {
        const id = this.more_hidden.find((tab) => flags[tab])
        return id ? flags[id] : null
    },
    // Arrow keys move between the menu's visible items.
    more_step(from, offset) {
        const items = Array.from(from.closest('.action-menu__list')?.querySelectorAll('a') ?? [])
            .filter((item) => item.style.display !== 'none')
        const index = items.indexOf(from)
        items[(index + offset + items.length) % items.length]?.focus()
    },
    more_focus_first(panel) {
        Array.from(panel?.querySelectorAll('a') ?? []).find((item) => item.style.display !== 'none')?.focus()
    },
`
