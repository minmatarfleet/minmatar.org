import { expect, userEvent, waitFor, within } from 'storybook/test'
import ShipRunOffer from '@components/blocks/freight/ShipRunOffer.astro'
import { TODAY, offer_options, offer_without_access } from '../../../fixtures/features/freight-ships'

type Ctx = { canvasElement: HTMLElement }

const url = '/partials/freight_ships_component/'

export default {
    title: 'Features/Freight/ShipRunOffer',
    component: ShipRunOffer,
    parameters: {
        docs: {
            description: {
                component: '“Offer to haul”: pick a capital, the route and the day.',
            },
        },
    },
    argTypes: {
        options: { control: 'object', description: '`ShipOfferOptions`.' },
        url: { control: 'text', description: 'The Ships partial.' },
        today: { control: 'text', description: 'The EVE day.' },
        open: { control: 'boolean', description: 'Open the dialog at once.' },
    },
    args: { options: offer_options, url, today: TODAY },
}

export const Offer = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Offer to haul' }))
        const dialog = within(await within(document.body).findByRole('dialog'))
        await waitFor(() => expect(dialog.getByRole('radio', { name: /Nidhoggur/ })).toBeChecked())
        await waitFor(() => expect(dialog.getByText('2B ISK of ships')).toBeVisible())
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Offer to haul' })).toBeEnabled())
    },
}

export const NeedsAccess = {
    args: { options: offer_without_access },
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Offer to haul' }))
        const dialog = within(await within(document.body).findByRole('dialog'))
        await expect(await dialog.findAllByRole('link', { name: 'Give access to its contracts' })).toHaveLength(2)
        await expect(await dialog.findByRole('button', { name: 'Offer to haul' })).toBeDisabled()
    },
}
