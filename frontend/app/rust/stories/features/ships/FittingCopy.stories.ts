import { expect, within } from 'storybook/test'
import FittingCopy from '@components/blocks/FittingCopy.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_fits, fit_check_over } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingCopy',
    component: FittingCopy,
    parameters: { docs: { description: { component: 'Copy for an opened fit. One red button, the fit that works: Copy fit, or Copy with swaps beside it when only the swaps make it fit. `header` is the title row, `bar` the phone viewer’s bottom bar.' } } },
    argTypes: {
        name: { control: 'text', description: 'The fit’s name, for the toast.' },
        eft: { control: 'text', description: 'The fit, as EFT.' },
        check: { control: 'object', description: 'Whether it fits (`FittingCheck`), or null when that is unknown.' },
        place: { control: 'text', description: '`header` or `bar`.' },
        oob: { control: 'boolean', description: 'Sent again out of band, after picking another character.' },
    },
    args: { name: 'Brawler', eft: '[Rifter, Brawler]', check: fit_check_over, place: 'bar' },
}

export const WithSwaps = {
    play: async ({ canvasElement }: PlayArgs) => {
        const buttons = [...canvasElement.querySelectorAll('button')]
        await expect(buttons.map((button) => button.dataset.variant)).toEqual(['secondary', 'primary'])
        await expect(within(canvasElement).getByText('Copy with swaps')).toBeVisible()
    },
}

export const Fits = {
    args: { check: fit_check_fits, place: 'header' },
    play: async ({ canvasElement }: PlayArgs) => {
        const buttons = [...canvasElement.querySelectorAll('button')]
        await expect(buttons.map((button) => button.dataset.variant)).toEqual(['primary'])
    },
}
