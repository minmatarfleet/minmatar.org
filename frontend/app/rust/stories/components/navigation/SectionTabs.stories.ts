import { expect, userEvent, waitFor, within } from 'storybook/test'
import SectionTabs from '@components/blocks/SectionTabs.astro'
import SectionTabPanel from '@components/blocks/SectionTabPanel.astro'
import { radio_control } from '../../_controls'

// Selecting a tab writes `#<tab>` to the URL; clear it so the next story starts on its default tab.
const reset_hash = () => {
    try { history.replaceState(null, '', location.pathname + location.search) } catch { /* sandboxed frame */ }
}

// The active tab lives in the component's Alpine state. (happy-dom, the vitest DOM, keeps returning stale
// `aria-selected`/`class` values for elements Alpine rebinds, so tab-state assertions read Alpine and the
// panels' visibility; `AriaSelectedFollowsTab` checks the attributes in a real browser.)
const active_tab = (root: HTMLElement): string => (window as any).Alpine.$data(root.querySelector('.section-tabs')).tab
const attr = (el: Element, name: string) => Array.from(el.attributes).find((a) => a.name === name)?.value

const tabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'fleets', label: 'Fleets', meta: '12' },
    { id: 'srp', label: 'SRP', meta: '3', flag: 'attention' },
]

const panels = (id_prefix: string) => [
    { component: SectionTabPanel, props: { id: 'overview', id_prefix, is_default: true }, slots: { default: '<p>Rattini Tribe at a glance: 48 pilots, 6 fleets this week.</p>' } },
    { component: SectionTabPanel, props: { id: 'fleets', id_prefix }, slots: { default: '<p>Upcoming: Rifter Fleet Friday 19:00 EVE.</p>' } },
    { component: SectionTabPanel, props: { id: 'srp', id_prefix }, slots: { default: '<p>3 SRP requests waiting for review.</p>' } },
]

export default {
    title: 'Components/Navigation/SectionTabs',
    component: SectionTabs,
    parameters: {
        docs: {
            description: {
                component: [
                    'Page-section tabs: a `tablist` of buttons plus `SectionTabPanel` children (one per tab id). Alpine keeps the active tab, with arrow-key, Home and End navigation and roving `tabindex`; the panel is shown with `hidden`, so every panel is in the DOM (use `LazyPartial` inside a panel to defer heavy content).',
                    'The active tab is mirrored to the URL hash (`history.replaceState`) and read back on load and on `hashchange`; `hash_aliases` maps hash prefixes to a tab, so `#campaign-system-42` opens Systems. The hash sync is browser-only behaviour; stories assert the tab state instead.',
                    '**Link mode:** give any tab an `href` and the component renders a `<nav aria-label>` of links to other pages (no panels, no Alpine). The active link gets `aria-current="page"`: the tab named by `active_tab`, else the tab whose `href` is the longest path prefix of the current page (`/fleets` is current on `/fleets/94/`). `variant="compact"` is the small in-card toggle and works in both modes.',
                    '`sync_hash={false}` keeps the active tab out of the URL: for tabs in a dialog or a card, where a `#tab` in the address bar would be wrong (it neither reads nor writes the hash).',
                    'Every tab change dispatches a bubbling `section-tabs:change` event with `detail.tab`, so a panel can load on opening: `hx-trigger="section-tabs:change[detail.tab==\'preview\'] from:closest .section-tabs"`.',
                    '**Overflow (priority+):** the default `tabs` row stays one line. The tabs that fit stay in it; the rest go into a final "More" `ActionMenu` of links, recomputed on resize (`ResizeObserver`, `section_tabs_overflow` in `@helpers/section_tabs_overflow`). The active tab always stays in the row: when it would overflow it takes the place of the last tab that fits. A tab with `more: true` is always in the menu, to offer fewer choices at first; opened, it shows just before More. A flagged tab in the menu puts its dot on More. Picking a menu item selects that tab (hash mode) or follows the link (link mode). Without JS the row wraps, as `pills` and `compact` always do.',
                    'Always pass the same `id_prefix` to the tabs and each panel: the tab/panel `id`s, `aria-controls` and `aria-labelledby` are derived from it. `variant="pills"` is for sub-tabs inside a panel.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        tabs: { control: 'object', description: 'The tabs: `id`, `label`, optional `meta` (count), `flag` (`attention` orange or `live` red dot), `more` (always in the More menu) and `icon: \'cog\'` for an icon-only tab.' },
        aria_label: { control: 'text', description: 'Accessible name of the tablist.' },
        id_prefix: { control: 'text', description: 'Prefix for the tab/panel ids; must match the panels\' `id_prefix`.' },
        hash_aliases: { control: 'object', description: 'Hash prefixes that open a tab, e.g. `{ \'campaign-system-\': \'systems\' }`.' },
        default_tab: { control: 'text', description: 'The tab shown when the URL names none; the first tab otherwise.' },
        variant: radio_control(['tabs', 'pills', 'compact'] as const, '`pills` for sub-tabs inside a tab panel; `compact` for small toggles inside a card.'),
        sync_hash: { control: 'boolean', description: 'Hash mode: mirror the active tab to the URL hash and read it on load (default on). Turn off for tabs inside a dialog or card.' },
        active_tab: { control: 'text', description: 'Link mode only: the id of the active tab. Otherwise the tab whose `href` is the longest prefix of the page path.' },
    },
    args: {
        tabs,
        aria_label: 'Tribe sections',
        id_prefix: 'tribe',
        hash_aliases: {},
        variant: 'tabs',
        slots: { default: panels('tribe') },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            await waitFor(() => expect(canvas.getByRole('tablist', { name: 'Tribe sections' })).toBeVisible())
            const overview = canvas.getByRole('tab', { name: 'Overview' })
            const fleets = canvas.getByRole('tab', { name: /Fleets/ })
            await expect(attr(overview, 'aria-selected')).toBe('true')
            await expect(attr(overview, 'class')).toContain('is-active')
            await expect(attr(fleets, 'aria-selected')).toBe('false')
            await expect(attr(fleets, 'tabindex')).toBe('-1')
            await waitFor(() => expect(canvas.getByRole('tabpanel', { name: 'Overview' })).toBeVisible())

            await userEvent.click(fleets)
            await waitFor(() => expect(active_tab(canvasElement)).toBe('fleets'))
            await waitFor(() => expect(canvas.getByText(/Rifter Fleet Friday/)).toBeVisible())
            await waitFor(() => expect(canvas.getByText(/48 pilots/)).not.toBeVisible())
        } finally {
            reset_hash()
        }
    },
}

export const ThreeTabs = {
    name: 'Click through three tabs',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            for (const [name, id, text] of [
                [/SRP/, 'srp', /3 SRP requests/],
                [/Fleets/, 'fleets', /Rifter Fleet Friday/],
                [/Overview/, 'overview', /48 pilots/],
            ] as const) {
                await userEvent.click(canvas.getByRole('tab', { name }))
                await waitFor(() => expect(active_tab(canvasElement)).toBe(id))
                await waitFor(() => expect(canvas.getByText(text)).toBeVisible())
                // Exactly one panel is shown at a time.
                await expect(canvas.getAllByRole('tabpanel')).toHaveLength(1)
            }
        } finally {
            reset_hash()
        }
    },
}

export const KeyboardNavigation = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            canvas.getByRole('tab', { name: 'Overview' }).focus()
            await userEvent.keyboard('{ArrowRight}')
            await waitFor(() => expect(active_tab(canvasElement)).toBe('fleets'))
            await waitFor(() => expect(canvas.getByRole('tab', { name: /Fleets/ })).toHaveFocus())
            await userEvent.keyboard('{End}')
            await waitFor(() => expect(active_tab(canvasElement)).toBe('srp'))
            // Wraps around at the end.
            await userEvent.keyboard('{ArrowRight}')
            await waitFor(() => expect(active_tab(canvasElement)).toBe('overview'))
            await userEvent.keyboard('{ArrowLeft}')
            await waitFor(() => expect(active_tab(canvasElement)).toBe('srp'))
            await userEvent.keyboard('{Home}')
            await waitFor(() => expect(active_tab(canvasElement)).toBe('overview'))
        } finally {
            reset_hash()
        }
    },
}

export const AriaSelectedFollowsTab = {
    name: 'aria-selected and roving tabindex follow the tab',
    // happy-dom reports stale attributes for Alpine-rebound elements; check them in a real browser.
    tags: ['browser'],
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            const fleets = canvas.getByRole('tab', { name: /Fleets/ })
            await userEvent.click(fleets)
            await waitFor(() => expect(fleets).toHaveAttribute('aria-selected', 'true'))
            await expect(fleets).toHaveAttribute('tabindex', '0')
            await expect(fleets).toHaveClass('is-active')
            await expect(canvas.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'false')
            await expect(canvas.getByRole('tab', { name: 'Overview' })).toHaveAttribute('tabindex', '-1')
            await expect(canvas.getAllByRole('tab', { selected: true })).toHaveLength(1)
        } finally {
            reset_hash()
        }
    },
}

export const MetaAndFlags = {
    name: 'Counts, flags and icon tab',
    args: {
        tabs: [
            ...tabs,
            { id: 'live', label: 'Live', meta: '1', flag: 'live' },
            { id: 'settings', label: 'Settings', icon: 'cog' },
        ],
        slots: {
            default: [
                ...panels('tribe'),
                { component: SectionTabPanel, props: { id: 'live', id_prefix: 'tribe' }, slots: { default: '<p>Strategic fleet forming now.</p>' } },
                { component: SectionTabPanel, props: { id: 'settings', id_prefix: 'tribe' }, slots: { default: '<p>Tribe settings.</p>' } },
            ],
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            await expect(canvasElement.querySelector('.section-tab__meta--attention')).toHaveTextContent('3')
            await expect(canvasElement.querySelector('.section-tab__meta--live')).toHaveTextContent('1')
            // The icon-only tab gets its name from `label` and a tooltip title.
            const cog = canvas.getByRole('tab', { name: 'Settings' })
            await expect(cog).toHaveClass('section-tab--icon')
            await expect(cog).toHaveAttribute('title', 'Settings')
            await userEvent.click(cog)
            await waitFor(() => expect(canvas.getByText('Tribe settings.')).toBeVisible())
        } finally {
            reset_hash()
        }
    },
}

export const DefaultTab = {
    name: 'Non-first default tab',
    args: { default_tab: 'srp', slots: { default: [
        { component: SectionTabPanel, props: { id: 'overview', id_prefix: 'tribe' }, slots: { default: '<p>Rattini Tribe at a glance: 48 pilots, 6 fleets this week.</p>' } },
        { component: SectionTabPanel, props: { id: 'fleets', id_prefix: 'tribe' }, slots: { default: '<p>Upcoming: Rifter Fleet Friday 19:00 EVE.</p>' } },
        { component: SectionTabPanel, props: { id: 'srp', id_prefix: 'tribe', is_default: true }, slots: { default: '<p>3 SRP requests waiting for review.</p>' } },
    ] } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(attr(canvas.getByRole('tab', { name: /SRP/ }), 'aria-selected')).toBe('true')
        await waitFor(() => expect(canvas.getByRole('tabpanel', { name: /SRP/ })).toBeVisible())
    },
}

export const Pills = {
    args: { variant: 'pills', aria_label: 'Fleet history range' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('.section-tabs--pills')).not.toBeNull()
        await waitFor(() => expect(within(canvasElement).getByRole('tablist', { name: 'Fleet history range' })).toBeVisible())
    },
}

export const IdsAreWired = {
    name: 'Tab and panel ids are wired',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const tab = canvas.getByRole('tab', { name: /Fleets/ })
        await expect(tab).toHaveAttribute('id', 'tribe-tab-fleets')
        await expect(tab).toHaveAttribute('aria-controls', 'tribe-panel-fleets')
        const panel = canvasElement.querySelector('#tribe-panel-fleets') as HTMLElement
        await expect(panel).toHaveAttribute('role', 'tabpanel')
        await expect(panel).toHaveAttribute('aria-labelledby', 'tribe-tab-fleets')
        await expect(panel).toHaveAttribute('hidden')
    },
}

export const Compact = {
    name: 'Compact (in-card toggle)',
    args: { variant: 'compact', aria_label: 'Chart range' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            await expect(canvasElement.querySelector('.section-tabs--compact')).not.toBeNull()
            await expect(canvasElement.querySelector('.section-tabs--pills')).toBeNull()
            await waitFor(() => expect(canvas.getByRole('tablist', { name: 'Chart range' })).toBeVisible())
            // Same hash/panel behaviour as the default variant.
            await userEvent.click(canvas.getByRole('tab', { name: /Fleets/ }))
            await waitFor(() => expect(active_tab(canvasElement)).toBe('fleets'))
            await waitFor(() => expect(canvas.getByText(/Rifter Fleet Friday/)).toBeVisible())
        } finally {
            reset_hash()
        }
    },
}

export const NoHashSync = {
    name: 'sync_hash off: the URL stays clean',
    args: { sync_hash: false, variant: 'compact', aria_label: 'Dialog sections' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        reset_hash()
        const canvas = within(canvasElement)
        await waitFor(() => expect(canvas.getByRole('tablist', { name: 'Dialog sections' })).toBeVisible())
        const changes: string[] = []
        canvasElement.addEventListener('section-tabs:change', (event) => changes.push((event as CustomEvent).detail.tab))
        await userEvent.click(canvas.getByRole('tab', { name: /Fleets/ }))
        await waitFor(() => expect(active_tab(canvasElement)).toBe('fleets'))
        await waitFor(() => expect(canvas.getByText(/Rifter Fleet Friday/)).toBeVisible())
        await expect(location.hash).toBe('')
        // Every change bubbles a `section-tabs:change` event, so an htmx panel can load when its tab opens.
        await expect(changes).toEqual(['fleets'])
    },
}

const link_tabs = [
    { id: 'home', label: 'Overview', href: '/' },
    { id: 'fleets', label: 'Fleets', href: '/not-this-page/fleets', meta: '12' },
    { id: 'srp', label: 'SRP', href: '/not-this-page/srp' },
]

export const LinkModeByPath = {
    name: 'Link mode: active by path prefix',
    args: { tabs: link_tabs, aria_label: 'Tribe pages', slots: {} },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const nav = canvas.getByRole('navigation', { name: 'Tribe pages' })
        await expect(canvas.queryByRole('tablist')).toBeNull()
        await expect(canvas.queryAllByRole('tabpanel')).toHaveLength(0)
        const links = within(nav).getAllByRole('link')
        await expect(links).toHaveLength(3)
        await expect(canvas.getByRole('link', { name: /Fleets/ })).toHaveAttribute('href', '/not-this-page/fleets')
        // `/` is a prefix of every page path; the other hrefs are not.
        await expect(canvas.getByRole('link', { name: 'Overview' })).toHaveAttribute('aria-current', 'page')
        await expect(canvas.getByRole('link', { name: 'Overview' })).toHaveClass('is-active')
        await expect(canvas.getByRole('link', { name: /Fleets/ })).not.toHaveAttribute('aria-current')
        await expect(canvasElement.querySelectorAll('[aria-current="page"]')).toHaveLength(1)
    },
}

export const LinkModeActiveTab = {
    name: 'Link mode: active_tab wins',
    args: { tabs: link_tabs, aria_label: 'Tribe pages', active_tab: 'srp', slots: {} },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'SRP' })).toHaveAttribute('aria-current', 'page')
        await expect(canvas.getByRole('link', { name: 'Overview' })).not.toHaveAttribute('aria-current')
        await expect(canvasElement.querySelectorAll('[aria-current="page"]')).toHaveLength(1)
        await expect(canvas.getByRole('link', { name: /Fleets/ }).querySelector('.section-tab__meta')).toHaveTextContent('12')
    },
}

export const LinkModeCompact = {
    name: 'Link mode: compact',
    args: { tabs: link_tabs, aria_label: 'Tribe pages', variant: 'compact', active_tab: 'fleets', slots: {} },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const nav = within(canvasElement).getByRole('navigation', { name: 'Tribe pages' })
        await expect(nav).toHaveClass('section-tabs--compact', 'section-tabs--links')
        await expect(within(nav).getByRole('link', { name: /Fleets/ })).toHaveAttribute('aria-current', 'page')
    },
}

// Priority+ overflow: six tabs in a narrow column, so some go into the More menu.
const many_tabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'fleets', label: 'Fleets', meta: '12' },
    { id: 'members', label: 'Members' },
    { id: 'doctrines', label: 'Doctrines' },
    { id: 'srp', label: 'SRP', meta: '3', flag: 'attention' },
    { id: 'history', label: 'History' },
]

const many_panels = (default_id: string) => many_tabs.map((tab) => ({
    component: SectionTabPanel,
    props: { id: tab.id, id_prefix: 'more', is_default: tab.id === default_id },
    slots: { default: `<p>${tab.label} panel.</p>` },
}))

const narrow = (Story: () => string) => `<div style="max-width: 28rem">${Story()}</div>`

// The More menu is teleported to <body>, outside the story canvas.
const more_menu = () => Array.from(document.body.querySelectorAll<HTMLElement>('.dropdown-panel.section-tabs-more-menu'))
    .find((panel) => getComputedStyle(panel).display !== 'none') as HTMLElement
const more_button = (root: HTMLElement) => within(root).getByRole('button', { name: 'More sections' })
const in_row = (root: HTMLElement) => Array.from(root.querySelectorAll<HTMLElement>('.section-tabs-list > .section-tab'))
    .filter((tab) => getComputedStyle(tab).display !== 'none')
    .map((tab) => tab.dataset.tab)
// The row is refitted once the web fonts load; read it after that.
const fonts_settled = async () => {
    await document.fonts?.ready
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
}

export const OverflowMore = {
    name: 'Narrow: the rest go into More',
    tags: ['browser'],
    decorators: [narrow],
    args: { tabs: many_tabs, id_prefix: 'more', aria_label: 'Tribe sections', slots: { default: many_panels('overview') } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            await fonts_settled()
            const more = await waitFor(() => {
                const button = more_button(canvasElement)
                expect(button).toBeVisible()
                return button
            })
            // One row: Overview stays, the last tabs moved into the menu.
            const row = in_row(canvasElement)
            await expect(row[0]).toBe('overview')
            await expect(row).not.toContain('history')
            await expect(more).toHaveAttribute('aria-haspopup', 'true')
            await expect(more).toHaveAttribute('aria-expanded', 'false')
            // The SRP tab's attention flag shows on the More button while SRP is in the menu.
            await expect(canvasElement.querySelector('.section-tabs-more')).toHaveAttribute('data-flag', 'attention')

            // Open: focus moves to the first item; the menu lists exactly the tabs not in the row.
            await userEvent.click(more)
            await waitFor(() => expect(more).toHaveAttribute('aria-expanded', 'true'))
            const items = await waitFor(() => within(more_menu()).getAllByRole('link'))
            await expect(items.map((item) => item.dataset.tab)).toEqual(many_tabs.map((tab) => tab.id).filter((id) => !row.includes(id)))
            // Focus moves on the next frame after opening; give a busy CI runner time.
            await waitFor(() => expect(items[0]).toHaveFocus(), { timeout: 3000 })

            // Escape closes it and returns focus to More.
            await userEvent.keyboard('{Escape}')
            await waitFor(() => expect(more).toHaveAttribute('aria-expanded', 'false'))
            await waitFor(() => expect(more).toHaveFocus())

            // Picking History from the menu opens its panel and swaps it into the row.
            await userEvent.click(more)
            await userEvent.click(await waitFor(() => within(more_menu()).getByRole('link', { name: 'History' })))
            await waitFor(() => expect(active_tab(canvasElement)).toBe('history'))
            await waitFor(() => expect(canvas.getByText('History panel.')).toBeVisible())
            await waitFor(() => expect(in_row(canvasElement)).toContain('history'))
            await waitFor(() => expect(canvas.getByRole('tab', { name: 'History' })).toHaveFocus())
            await expect(more).toHaveAttribute('aria-expanded', 'false')
        } finally {
            reset_hash()
        }
    },
}

export const ActiveTabInOverflow = {
    name: 'Narrow: the active tab stays in the row',
    tags: ['browser'],
    decorators: [narrow],
    args: { tabs: many_tabs, id_prefix: 'more', aria_label: 'Tribe sections', default_tab: 'history', slots: { default: many_panels('history') } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            await fonts_settled()
            await waitFor(() => expect(more_button(canvasElement)).toBeVisible())
            const row = in_row(canvasElement)
            // History is the last tab but active, so it took the place of the last tab that fit.
            await expect(row).toContain('history')
            await expect(row[0]).toBe('overview')
            await expect(row.length).toBeLessThan(many_tabs.length)
            await expect(canvas.getByRole('tab', { name: 'History' })).toHaveAttribute('aria-selected', 'true')
            // Arrow keys still walk every tab; a tab from the menu comes into the row.
            canvas.getByRole('tab', { name: 'History' }).focus()
            await userEvent.keyboard('{ArrowLeft}')
            await waitFor(() => expect(active_tab(canvasElement)).toBe('srp'))
            await waitFor(() => expect(in_row(canvasElement)).toContain('srp'))
            await waitFor(() => expect(canvas.getByRole('tab', { name: /SRP/ })).toHaveFocus())
        } finally {
            reset_hash()
        }
    },
}

export const NoOverflow = {
    name: 'Wide: every tab fits, no More',
    args: { tabs: many_tabs, id_prefix: 'more', aria_label: 'Tribe sections', slots: { default: many_panels('overview') } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const canvas = within(canvasElement)
            await waitFor(() => expect(canvas.getByRole('tablist', { name: 'Tribe sections' })).toBeVisible())
            await expect(canvas.getAllByRole('tab')).toHaveLength(many_tabs.length)
            // The More button stays hidden when nothing overflows.
            await expect(canvasElement.querySelector('.section-tabs-more')).not.toBeVisible()
            await expect(canvas.queryByRole('button', { name: 'More sections' })).toBeNull()
            await userEvent.click(canvas.getByRole('tab', { name: 'History' }))
            await waitFor(() => expect(active_tab(canvasElement)).toBe('history'))
            await waitFor(() => expect(canvas.getByText('History panel.')).toBeVisible())
        } finally {
            reset_hash()
        }
    },
}

export const LinkModeOverflow = {
    name: 'Link mode: narrow, the rest go into More',
    tags: ['browser'],
    decorators: [narrow],
    args: {
        tabs: many_tabs.map((tab) => ({ ...tab, href: `/not-this-page/${tab.id}` })),
        aria_label: 'Tribe pages',
        active_tab: 'history',
        slots: {},
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await fonts_settled()
        const more = await waitFor(() => {
            const button = more_button(canvasElement)
            expect(button).toBeVisible()
            return button
        })
        await expect(in_row(canvasElement)).toContain('history')
        await userEvent.click(more)
        // Menu items are real links to the other pages.
        const link = await waitFor(() => within(more_menu()).getByRole('link', { name: 'Doctrines' }))
        await expect(link).toHaveAttribute('href', '/not-this-page/doctrines')
        await userEvent.keyboard('{Escape}')
        await waitFor(() => expect(more).toHaveAttribute('aria-expanded', 'false'))
    },
}

export const AlwaysInMore = {
    name: 'Wide: some tabs are always in More',
    tags: ['browser'],
    args: {
        tabs: many_tabs.map((tab, index) => ({ ...tab, more: index >= 3 })),
        id_prefix: 'more',
        aria_label: 'Tribe sections',
        slots: { default: many_panels('overview') },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        try {
            const ids = many_tabs.map((tab) => tab.id)
            const last = ids[ids.length - 1]
            await fonts_settled()
            await waitFor(() => expect(more_button(canvasElement)).toBeVisible())
            await expect(in_row(canvasElement)).toEqual(ids.slice(0, 3))
            // Opened, a tab from the menu shows after the others.
            await userEvent.click(more_button(canvasElement))
            const link = await waitFor(() => within(more_menu()).getByRole('link', { name: 'History' }))
            await expect(within(more_menu()).getAllByRole('link')).toHaveLength(ids.length - 3)
            await userEvent.click(link)
            await waitFor(() => expect(in_row(canvasElement)).toEqual([...ids.slice(0, 3), last]))
        } finally {
            reset_hash()
        }
    },
}
