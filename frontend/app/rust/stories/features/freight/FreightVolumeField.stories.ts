import { expect, within } from 'storybook/test'
import FreightVolumeField from '@components/blocks/freight/FreightVolumeField.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightVolumeField',
    component: FreightVolumeField,
    parameters: {
        docs: {
            description: {
                component: [
                    'The freight checkout\'s Volume field. The pilot types any amount ("60k", "60,000"); on a freeform lane it is locked to the full load.',
                    'Under a standard route\'s minimum fee a gold box joins the field: what the fee pays for, and how much more fits for the same fee (`freight_minimum`). It takes the place of the hint, inside a status region the quote partial refills, so it is announced when it appears.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        locked: { control: 'boolean', description: 'Locked to the full load.' },
        max_m3: { control: 'number', description: 'The full load the locked field shows.' },
        hint: { control: 'text', description: 'The quiet line under the field.' },
        minimum: { control: 'object', description: '`FreightMinimum`: the haul is under the minimum fee.' },
        error: { control: 'text', description: 'A quote error about the volume.' },
    },
    args: { hint: 'Maximum of 350,000 m³.' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('textbox', { name: 'Volume' })).toBeEnabled()
        await expect(canvas.getByText('Maximum of 350,000 m³.')).toBeVisible()
        await expect(canvas.getByRole('status')).toBeEmptyDOMElement()
    },
}

export const UnderTheMinimum = {
    args: { hint: null, minimum: { minimum_m3: 50_000, add_m3: 40_000 } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('status')).toHaveTextContent('Paying the 50,000 m³ minimum')
        await expect(canvas.getByRole('status')).toHaveTextContent('Add 40,000 m³ for the same fee.')
        await expect(canvas.getByRole('textbox', { name: 'Volume' })).toHaveAttribute('aria-describedby', expect.stringContaining('freight-m3-minimum'))
    },
}

export const FullLoad = {
    args: { locked: true, max_m3: 350_000, hint: 'This route only allows full loads.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('textbox', { name: 'Volume' })).toBeDisabled()
        await expect(canvas.getByRole('textbox', { name: 'Volume' })).toHaveValue('350,000')
        await expect(canvas.getByRole('status')).toBeEmptyDOMElement()
    },
}
