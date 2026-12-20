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
                    'The one page header (#3619). The title, with the count under it and the `?` help beside it; one primary action on the right; the page\'s siblings as tabs under the title, with search, filters and view toggles to the right of the tabs.',
                    'The `primary` slot is wrapped in `PageActions`, so below the `xl` breakpoint the primary moves into the bottom bar. Admin and chief tools do not go here: put them in `PageFoot` at the end of the page.',
                    'Define a sibling group\'s tabs once (`src/helpers/page_tabs.ts`) and pass the same list on every page of the group. The active tab is the one whose `href` matches the URL, or `active_tab`.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        title: { control: 'text', description: 'The page title.' },
        tabs: { control: 'object', description: 'Sibling pages as link tabs (`PageHeadingTab[]`).' },
        tabs_label: { control: 'text', description: 'Accessible name of the tab list.' },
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
