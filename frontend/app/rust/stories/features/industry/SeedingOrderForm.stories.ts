import { expect, userEvent, waitFor, within } from 'storybook/test'
import SeedingOrderForm from '@components/blocks/market_seeding/SeedingOrderForm.astro'
import { seeding_quote, seeding_quote_small } from '../../../fixtures/features/market'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/SeedingOrderForm',
    component: SeedingOrderForm,
    parameters: {
        docs: {
            description: {
                component: '"Your seeding order" in the site\'s modal: how many of each, how it gets there, and what it makes. Changing an amount prices the form again.',
            },
        },
    },
    argTypes: {
        quote: { control: 'object', description: 'The answer of `/api/market/seeding/quote`.' },
        haul: { control: 'inline-radio', options: ['freight', 'self'] },
        editing: { control: 'boolean', description: 'The pilot has an order already.' },
        error: { control: 'text' },
    },
    args: { quote: seeding_quote, haul: 'freight', market: 'staging', editing: false },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('textbox', { name: 'Gyrostabilizer II' })).toHaveValue('100')
        await expect(canvas.getByText('1.7M ISK')).toBeVisible()
        await userEvent.click(canvas.getByRole('radio', { name: /Haul it yourself/ }))
        await waitFor(() => expect(canvas.getByText('26M ISK')).toBeVisible())
        await expect(canvas.getByRole('button', { name: 'Create seeding order' })).toBeVisible()
    },
}

export const TooSmallForFreight = {
    args: { quote: seeding_quote_small },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('You lose')).toBeVisible()
        await expect(canvas.getByText('Haul it yourself to make 13M ISK.')).toBeVisible()
    },
}

export const NotSaved = {
    args: { editing: true, error: 'Pick at least one item or fit.' },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Pick at least one item or fit.')
        await expect(canvas.getByRole('button', { name: 'Save seeding order' })).toBeVisible()
    },
}
