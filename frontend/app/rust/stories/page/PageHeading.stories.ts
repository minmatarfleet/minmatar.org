import { expect, within } from 'storybook/test'
import PageHeading from '@components/page/PageHeading.astro'
import PageHelp from '@components/page/PageHelp.astro'
import Button from '@components/blocks/Button.astro'
import Input from '@components/blocks/Input.astro'

const ORDERS_TABS = [
    { id: 'orders', label: 'Orders', href: '/industry/orders/' },
    { id: 'summary', label: 'Summary', href: '/industry/orders/summary/' },
    { id: 'history', label: 'History', href: '/industry/orders/history/' },
]

export default {
    title: 'Page/PageHeading',
    component: PageHeading,
    parameters: {
        docs: {
            description: {
                component: [
                    'The one header of a page (#4006); `PageLayout` draws it for you. The title, with share and then info attached to its end; one red button level with it (`primary`), with at most one grey one beside it (`secondary`), neither with an icon; the sibling pages as tabs under the title, on its left edge.',
                    'The buttons are also the page\'s bottom bar (`PageBar`): they move into it on phones, and on desktop once they have scrolled away. Search, filters and the count are the first line of the list, under the tabs.',
                    'Define a sibling group\'s tabs once (`src/helpers/page_tabs.ts`) and pass the same list on every page of the group. Settings is the tab with `icon: \'cog\'`: a gear at the right end, never inside More. The active tab is the one whose `href` matches the URL, or `active_tab`. Admin tools go in `PageFoot`.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        title: { control: 'text', description: 'The page title.' },
        tabs: { control: 'object', description: 'Sibling pages as link tabs (`PageHeadingTab[]`).' },
        tabs_label: { control: 'text', description: 'Accessible name of the tab list.' },
        bar_title: { control: 'text', description: 'What the bottom bar calls the page; the title by default.' },
        active_tab: { control: 'text', description: 'Id of the active tab; defaults to the tab whose href matches the URL.' },
    },
    args: {
        title: 'Orders',
        tabs: ORDERS_TABS,
        tabs_label: 'Orders pages',
        active_tab: 'orders',
        slots: {
            count: 'Showing 42 orders',
            primary: { component: Button, props: { variant: 'primary', size: 'sm', href: '/industry/orders/create/' }, slots: { default: 'Create order' } },
            toolbar: { component: Input, props: { type: 'search', placeholder: 'Search', size: 'sm', width: '250px' } },
        },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Orders' })).toBeVisible()
        await expect(canvas.getByText('Showing 42 orders')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Create order' })).toHaveAttribute('href', '/industry/orders/create/')
        await expect(canvas.getByRole('link', { name: 'History' })).toHaveAttribute('href', '/industry/orders/history/')
        await expect(canvas.getByPlaceholderText('Search')).toBeVisible()
    },
}

export const ActiveTab = {
    args: { active_tab: 'history' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const current = canvasElement.querySelectorAll('a[aria-current="page"]')
        await expect(current.length).toBeGreaterThan(0)
        for (const link of current) await expect(link.textContent).toMatch(/History/)
    },
}

export const WithHelp = {
    args: {
        slots: {
            count: 'Showing 42 orders',
            help: { component: PageHelp, slots: { dialog: 'Orders are what fleet commanders and seeders need built.' } },
            toolbar: { component: Input, props: { type: 'search', placeholder: 'Search', size: 'sm' } },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Learn more' })).toBeVisible()
        await expect(canvas.queryByRole('link', { name: 'Create order' })).toBeNull()
    },
}

export const TwoButtons = {
    name: 'A second, grey button',
    args: {
        slots: {
            secondary: { component: Button, props: { variant: 'secondary', size: 'sm' }, slots: { default: 'Copy list' } },
            primary: { component: Button, props: { variant: 'primary', size: 'sm' }, slots: { default: 'Create order' } },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const names = within(canvasElement).getAllByRole('button').map((button) => button.textContent?.trim())
        await expect(names.indexOf('Copy list')).toBeLessThan(names.indexOf('Create order'))
    },
}

export const SettingsTab = {
    name: 'Settings as a gear',
    args: { tabs: [...ORDERS_TABS, { id: 'settings', label: 'Settings', href: '/industry/orders/settings/', icon: 'cog' }] },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const gears = within(canvasElement).getAllByRole('link', { name: 'Settings' })
        await expect(gears).toHaveLength(1)
        await expect(gears[0]).toHaveAttribute('href', '/industry/orders/settings/')
    },
}

export const NoTabs = {
    args: {
        title: 'Moons',
        tabs: [],
        slots: {
            primary: { component: Button, props: { variant: 'primary', size: 'sm' }, slots: { default: 'Add moon' } },
            toolbar: { component: Button, props: { size: 'sm', color: 'transparent' }, slots: { default: 'Filters' } },
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('navigation')).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Filters' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Add moon' })).toBeVisible()
    },
}
