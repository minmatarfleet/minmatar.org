import { expect, within } from 'storybook/test'
import FittingCopy from '@components/blocks/FittingCopy.astro'
import type { PlayArgs } from './_helpers'
import { fit_check_fits, fit_check_over } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingCopy',
    component: FittingCopy,
    parameters: { docs: { description: { component: 'Copy for an opened fit. Red is the button that works: Copy when the fit fits, Copy with swaps when only the swaps do. `bar` is the phone viewer’s bottom bar and shows both.' } } },
    argTypes: {
        eft: { control: 'text', description: 'The fit, as EFT.' },
        check: { control: 'object', description: 'Whether it fits (`FittingCheck`), or null when that is unknown.' },
        place: { control: 'text', description: '`header` or `bar`.' },
        oob: { control: 'boolean', description: 'Sent again out of band, after picking another character.' },
    },
    args: { eft: '[Rifter, Brawler]', check: fit_check_over, place: 'bar' },
}

export const WithSwaps = {
    play: async ({ canvasElement }: PlayArgs) => {
        const buttons = [...canvasElement.querySelectorAll('button')]
        await expect(buttons.map((button) => button.dataset.variant)).toEqual(['primary', 'secondary'])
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
