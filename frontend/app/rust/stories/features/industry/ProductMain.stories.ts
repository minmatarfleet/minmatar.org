import { expect, within } from 'storybook/test'
import ProductMain from '@components/blocks/industry/ProductMain.astro'
import {
    insights_component,
    insights_material,
    insights_quiet,
    insights_ship,
    product_component,
    product_material,
    product_ship,
} from '../../../fixtures/features/products'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/ProductMain',
    component: ProductMain,
    parameters: {
        docs: { description: { component: 'The main column of a product\'s page: open orders to claim, the ISK it moves by way and week, what it is made from and what uses it.' } },
    },
    argTypes: {
        product: { control: 'object', description: '`Product` from the products API.' },
        state: { control: 'object', description: '`InsightsState`: the figures, or why they are missing.' },
    },
    args: { product: product_ship, state: { status: 'ready', insights: insights_ship } },
}

export const ShipWithAnOrder = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: `Claim: 12 for Amamake by ${eve_day_short('en', '2027-01-04')}` })).toHaveAttribute('href', '/industry/orders/3531/')
        await expect(canvas.getByRole('heading', { name: 'Each week' })).toBeVisible()
    },
}
export const Component = {
    args: { product: product_component, state: { status: 'ready', insights: insights_component } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Archon')).toBeVisible()
    },
}
export const Material = {
    args: { product: product_material, state: { status: 'ready', insights: insights_material } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('Buyback')[0]).toBeVisible()
        await expect(canvas.queryByRole('heading', { name: 'Made from' })).toBeNull()
    },
}
export const NothingMoved = {
    args: { state: { status: 'ready', insights: insights_quiet } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('None').length).toBeGreaterThanOrEqual(3)
    },
}
export const SignedOut = {
    args: { state: { status: 'signed_out' } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Sign in with your main character' })).toBeVisible()
        await expect(canvas.queryByRole('heading', { name: 'Each week' })).toBeNull()
    },
}
export const StillComputing = {
    args: { state: { status: 'slow' } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'ISK moved' })).toBeVisible()
        await expect(canvas.queryByRole('heading', { name: 'Each week' })).toBeNull()
    },
}
