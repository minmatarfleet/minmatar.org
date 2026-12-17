import { expect, within } from 'storybook/test'
import BrsSideRows from '@components/blocks/brs/BrsSideRows.astro'
import { brs_two_sides, brs_many_sides } from '../../../fixtures/features/battle-reports'

export default {
    title: 'Features/Fleets/BrsSideRows',
    component: BrsSideRows,
    parameters: {
        docs: {
            description: {
                component: 'The sides of a battle report (`/brs/<slug>`): one row each with the logo of its biggest group, its name, its pilots and a bar for the ISK it lost, scaled to the side that lost the most. Any number of sides, each in its own colour.',
            },
        },
    },
    argTypes: {
        sides: { control: 'object', description: 'The report\'s sides, in order.' },
    },
    args: { sides: brs_two_sides },
    decorators: [(Story: () => string) => `<div style="width: 900px; max-width: 100%">${Story()}</div>`],
}

export const TwoSides = {
    args: { sides: brs_two_sides },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.brs-sides__row').length).toBe(2)
        await expect(canvas.getByText('Slide On Contact')).toBeVisible()
        await expect(canvas.getByText('290 pilots')).toBeVisible()
        const bars = canvasElement.querySelectorAll<HTMLElement>('.brs-sides__bar span')
        await expect(bars[1].style.width).toMatch(/^100(\.0)?%$/)
    },
}

export const FiveNamedSides = {
    args: { sides: brs_many_sides },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.brs-sides__row').length).toBe(5)
        await expect(canvas.getByText('Late arrivals')).toBeVisible()
        await expect(canvas.getByText('5 pilots')).toBeVisible()
    },
}
