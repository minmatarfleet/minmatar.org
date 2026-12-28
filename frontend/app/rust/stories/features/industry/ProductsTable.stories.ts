import { expect, userEvent, waitFor, within } from 'storybook/test'
import ProductsTable from '@components/blocks/industry/ProductsTable.astro'
import { products_moved, products_moved_many } from '../../../fixtures/features/products'

type Ctx = { canvasElement: HTMLElement }

const shown = (root: HTMLElement) =>
    Array.from(root.querySelectorAll<HTMLElement>('.products-table__row:not([hidden]) a')).map((link) => link.textContent)

export default {
    title: 'Features/Industry/ProductsTable',
    component: ProductsTable,
    parameters: {
        docs: {
            description: {
                component: 'What every product of a Supply Chain tab moves in a month (`/industry/products/`). Picking a way ranks by it alone and dims the rest of each bar; the picker is also the colour key. 20 rows, then more on scroll.',
            },
        },
    },
    argTypes: {
        tab: { control: 'select', options: ['ships', 'components', 'materials'], description: 'The tab: its ways, types and words.' },
        products: { control: 'object', description: '`ProductMovedItem[]`; the other tabs\' are left out.' },
    },
    args: { tab: 'ships', products: products_moved },
}

export const Ships = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Typhoon', 'Revelation', 'Hurricane', 'Vexor', 'Bhaalgorn', 'Rifter']))
        await userEvent.click(canvas.getByRole('button', { name: 'Units a month' }))
        await waitFor(() => expect(shown(canvasElement)[0]).toBe('Typhoon'))
        await expect(shown(canvasElement)[1]).toBe('Hurricane')
        await userEvent.click(canvas.getByRole('button', { name: 'Ship' }))
        await waitFor(() => expect(shown(canvasElement)[0]).toBe('Bhaalgorn'))
    },
}

export const OneWay = {
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(within(canvasElement).getByRole('radio', { name: 'Contracts' }))
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Revelation', 'Typhoon', 'Bhaalgorn', 'Vexor', 'Hurricane']))
        const row = within(canvasElement).getByRole('link', { name: 'Bhaalgorn' }).closest('[role=row]') as HTMLElement
        await expect(within(row).getByText('Under 1')).toBeVisible()
    },
}

export const NoMatch = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.type(canvas.getByRole('searchbox'), 'Naglfar')
        await waitFor(() => expect(canvas.getByText('No ships match.')).toBeVisible())
        await userEvent.click(canvas.getByRole('button', { name: 'Clear filters' }))
        await waitFor(() => expect(shown(canvasElement)).toHaveLength(6))
    },
}

export const Components = {
    args: { tab: 'components' },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Core Temperature Regulator', 'Capital Drone Bay']))
    },
}
export const Materials = {
    args: { tab: 'materials' },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(shown(canvasElement)).toEqual(['Pyerite', 'Oxygen Isotopes']))
    },
}
export const ManyRows = {
    args: { products: products_moved_many },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(shown(canvasElement)[0]).toBe('Hull 01'))
        await expect(shown(canvasElement).length).toBeLessThan(45)
    },
}
