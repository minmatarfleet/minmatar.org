import { expect, userEvent, waitFor, within } from 'storybook/test'
import ProductAside from '@components/blocks/industry/ProductAside.astro'
import { insights_component, insights_material, insights_ship } from '../../../fixtures/features/products'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/ProductAside',
    component: ProductAside,
    parameters: {
        docs: { description: { component: 'The side column of a product\'s page: who builds it and what is for sale, or where to mine a material.' } },
    },
    argTypes: {
        insights: { control: 'object', description: '`ProductInsights`; null leaves the column empty until they are ready.' },
        oob: { control: 'boolean', description: 'Sent by the partial, which replaces the column in place.' },
    },
    args: { insights: insights_ship },
}

export const Ship = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('listitem')).toHaveLength(5)
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 7' }))
        await waitFor(() => expect(canvas.getAllByRole('listitem')).toHaveLength(7))
    },
}
export const Component = {
    args: { insights: insights_component },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('listitem')).toHaveLength(2)
        await expect(canvas.queryByText('Contracts')).toBeNull()
    },
}
export const Material = {
    args: { insights: insights_material },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pyroxeres')).toBeVisible()
        await expect(canvas.queryByText('For sale')).toBeNull()
    },
}
