import { expect, userEvent, waitFor, within } from 'storybook/test'
import SeedingTab from '@components/blocks/market_seeding/SeedingTab.astro'
import { fit_row, item_row } from '@helpers/seeding'
import { seeding_fits, seeding_items, seeding_orders, seeding_own_order } from '../../../fixtures/features/market'

type PlayArgs = { canvasElement: HTMLElement }

// The page (SeedingPage) owns what is picked.
const PICKS = `{
    picks: [],
    set_picks(picks) { this.picks = picks },
    toggle_pick(key) { this.picks = this.picks.includes(key) ? this.picks.filter((pick) => pick !== key) : [...this.picks, key] },
    set_amounts() {},
}`.replaceAll('"', '&quot;')

export default {
    title: 'Features/Industry/SeedingTab',
    component: SeedingTab,
    parameters: {
        docs: {
            description: {
                component: 'A list tab of Market seeding (`/market/ops/` and `/market/ops/contracts/`): what to bring, and the seeding orders on their way. Basic is a short list; Advanced has every row with filters and sorting. The pilot\'s own order comes first, opened.',
            },
        },
    },
    argTypes: {
        kind: { control: 'inline-radio', options: ['items', 'fits'] },
        rows: { control: 'object', description: 'From `item_row` or `fit_row` (`@helpers/seeding`).' },
        orders: { control: 'object', description: 'Null when the viewer can\'t make seeding orders: no tick boxes.' },
        params: { control: 'object', description: 'The market, and Basic or Advanced.' },
    },
    args: {
        kind: 'items',
        rows: seeding_items.map(item_row),
        orders: seeding_orders,
        params: { market: 'staging', view: 'basic', item: 0 },
        market_name: 'Amamake',
        note: 'Stock checked at 19:15 EVE',
    },
    decorators: [(Story: () => string) => `<div x-data="${PICKS}">${Story()}</div>`],
}

export const Basic = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pick what you\'ll bring to Amamake.')).toBeVisible()
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Show 1 more that loses ISK' })).toBeVisible())
        await expect(canvas.getByRole('button', { name: 'Magnetic Field Stabilizer II', hidden: true })).not.toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Show 1 more that loses ISK' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Magnetic Field Stabilizer II' })).toBeVisible())
        await expect(canvas.getByRole('button', { name: 'Kara Voss' })).toBeVisible()
    },
}

export const SignedOut = {
    args: { orders: null },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('What Amamake is running out of.')).toBeVisible()
        await expect(canvas.queryAllByRole('checkbox')).toHaveLength(0)
    },
}

export const Advanced = {
    args: { params: { market: 'staging', view: 'advanced', item: 0 } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        const names = () => Array.from(canvasElement.querySelectorAll<HTMLElement>('[data-seeding-row]:not([hidden])')).map((row) => row.dataset.seedingRow)
        await expect(names()).toEqual(['i519', 'i3057', 'i17634', 'i2281', 'i9944'])
        await userEvent.click(canvas.getByRole('button', { name: 'Days of supply' }))
        await waitFor(() => expect(names()[0]).toBe('i2281'))
        await userEvent.type(canvas.getByRole('searchbox', { name: 'Search items' }), 'rifterr')
        await waitFor(() => expect(canvas.getByText('No items match "rifterr".')).toBeVisible())
        await userEvent.click(canvas.getByRole('button', { name: 'Clear search' }))
        await waitFor(() => expect(names()).toHaveLength(5))
    },
}

export const YourOrder = {
    args: { orders: [seeding_own_order, ...seeding_orders] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'You' })).toHaveAttribute('aria-expanded', 'true')
        await expect(canvas.getByRole('button', { name: 'Mark as listed' })).toBeVisible()
        await userEvent.click(canvas.getByRole('radio', { name: /Haul it yourself/ }))
        await waitFor(() => expect(canvas.getByText('26M ISK')).toBeVisible())
        // What the pilot already brings isn't on the list under it.
        await expect(canvas.queryByRole('button', { name: 'Gyrostabilizer II', hidden: true })).toBeNull()
    },
}

export const Contracts = {
    args: { kind: 'fits', rows: seeding_fits.map(fit_row), orders: [], note: undefined },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Nobody is selling these in Amamake.')).toBeVisible()
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Show 1 more' })).toBeVisible())
    },
}

// The deployment asks for amounts, so a fit can be up and still be short.
export const Amounts = {
    args: {
        kind: 'fits',
        rows: seeding_fits.slice(0, 2).map((fit) => fit_row({ ...fit, listed: 12, wanted: 45, sold_30d: 0 })),
        orders: [],
        params: { market: 'deployment', view: 'basic', item: 0 },
        market_name: 'Assah',
        note: undefined,
    },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Assah needs more of these on contract.')).toBeVisible()
        await expect(canvas.getAllByText('12 of 45 in stock')).toHaveLength(2)
    },
}

export const Stocked = {
    args: { rows: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Amamake is stocked.')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'See every item we sell' })).toHaveAttribute('href', '/market/ops/?view=advanced')
    },
}
