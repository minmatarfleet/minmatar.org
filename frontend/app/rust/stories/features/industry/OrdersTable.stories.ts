import { expect, within } from 'storybook/test'
import OrdersTable from '@components/blocks/OrdersTable.astro'
import {
    location_amamake_busy,
    location_amamake_empty,
    location_amamake_single,
    location_auga,
    location_rens,
} from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

// The station reel is a Swiper, which the site loads from a script tag. Storybook's browser has it; the test environment does not.
const w = globalThis as any
if (!w.Swiper) w.Swiper = class { slideNext() {} slideTo() {} destroy() {} }

// The page's Alpine scope: the search box's text, and `show_item($el)`, which every row asks whether it matches.
const page_scope = (search: string) => (story: () => unknown) =>
    `<div x-data="{ item_name_filter: '${search}', orders_count: 0, countVisibleElements() { return 0 }, show_item() { return this.item_name_filter === '' } }">${story()}</div>`

export default {
    title: 'Features/Industry/OrdersTable',
    component: OrdersTable,
    parameters: {
        docs: {
            description: {
                component: [
                    'The order board at `/industry/orders/` (open) and `/industry/orders/history/` (finished): a reel of stations with their order counts, then the active station\'s orders as rows. Clicking a station reloads the page filtered to it.',
                    'Scenarios show a station with many orders, a single order, an empty station, a search with no match, the other stations in the reel, and the history variant whose reel links point at the history path. The page supplies the search text and the Alpine `show_item()` filter, so the stories wrap the block in a stand-in scope.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        active_orders_locations: { control: 'object', description: 'The station being shown and its orders (`OrderLocation`).' },
        non_active_orders_locations: { control: 'object', description: 'Other stations, rendered as the rest of the reel.' },
        is_history: { control: 'boolean', description: 'History view: reel links go to `/industry/orders/history`.' },
    },
    args: {
        active_orders_locations: location_amamake_busy,
        non_active_orders_locations: [location_rens, location_auga],
        is_history: false,
    },
}

export const BusyStation = {
    decorators: [page_scope('')],
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('[id^="order-item-"]')).toHaveLength(12)
        await expect(canvas.getByText('12 orders')).toBeInTheDocument()
        await expect(canvas.getByText('2 orders')).toBeInTheDocument()
        await expect(canvas.getByText('1 order')).toBeInTheDocument()
        await expect(canvasElement.querySelector('a[href="/industry/orders/8300/"]')).not.toBeNull()
    },
}

export const SingleOrder = {
    decorators: [page_scope('')],
    args: { active_orders_locations: location_amamake_single, non_active_orders_locations: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('[id^="order-item-"]')).toHaveLength(1)
        await expect(canvas.getByText('1 order')).toBeInTheDocument()
        await expect(canvas.getByText('Hurricane')).toBeInTheDocument()
    },
}

export const EmptyStation = {
    decorators: [page_scope('')],
    args: { active_orders_locations: location_amamake_empty, non_active_orders_locations: [location_rens] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('[id^="order-item-"]')).toHaveLength(0)
        await expect(canvas.getByText('0 orders')).toBeInTheDocument()
        await expect(canvas.getByText('The capacitor is empty!')).toBeInTheDocument()
    },
}

export const NoMatch = {
    decorators: [page_scope('vexrox')],
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('The capacitor is empty!')).toBeInTheDocument()
        await expect(canvas.getByRole('button', { name: 'Clear search' })).toBeInTheDocument()
    },
}

export const StationLinks = {
    decorators: [page_scope('')],
    play: async ({ canvasElement }: Ctx) => {
        const hrefs = [...canvasElement.querySelectorAll('a')].map(a => a.getAttribute('href') ?? '')
        await expect(hrefs.some(href => href.startsWith('/industry/orders?location_name=Rens'))).toBe(true)
        await expect(hrefs.some(href => href.startsWith('/industry/orders?location_name=Auga'))).toBe(true)
        await expect(hrefs.some(href => href.includes('/history'))).toBe(false)
    },
}

export const History = {
    decorators: [page_scope('')],
    args: { is_history: true, active_orders_locations: location_rens, non_active_orders_locations: [location_amamake_single] },
    play: async ({ canvasElement }: Ctx) => {
        const hrefs = [...canvasElement.querySelectorAll('a')].map(a => a.getAttribute('href') ?? '')
        await expect(hrefs.some(href => href.startsWith('/industry/orders/history?location_name='))).toBe(true)
        await expect(canvasElement.querySelectorAll('[id^="order-item-"]')).toHaveLength(2)
    },
}
