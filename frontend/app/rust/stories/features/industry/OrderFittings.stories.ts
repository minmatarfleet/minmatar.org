import { expect, userEvent, waitFor, within } from 'storybook/test'
import OrderFittings from '@components/blocks/industry/OrderFittings.astro'
import { builder, coming_back, owner } from '../../../fixtures/features/order-fittings'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/OrderFittings',
    component: OrderFittings,
    parameters: {
        docs: { description: { component: 'The Fittings tab of an industry order: the ships the pilot has to fit, and the purchase lists they made. They buy, move and fit everything themselves.' } },
    },
    argTypes: {
        order_id: { control: 'number', description: 'The industry order.' },
        fittings: { control: 'object', description: '`OrderFittings`.' },
        url: { control: 'text', description: 'The partial that makes the list.' },
        error: { control: 'text', description: 'Why the last try was refused.' },
        lines: { control: 'object', description: 'What the pilot had filled in, after a refusal.' },
    },
    args: { order_id: 901, fittings: builder, url: '/partials/order_fittings_component?order_id=901' },
}

/** A builder: the order says which fit, and they deliver the ships fitted. */
export const Builder = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Deliver')).toBeVisible()
        await waitFor(() => expect(canvas.getByText('822M ISK')).toBeVisible())
        await expect(canvas.queryByRole('combobox')).toBeNull()
    },
}

/** The order's owner picks a fit. A ship the site has no fit for says so. */
export const Owner = {
    args: { fittings: owner },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await waitFor(() => expect(canvas.getByText(/^5\.\d+B ISK$/)).toBeVisible())
        await expect(canvas.queryByText('Deliver')).toBeNull()
        await expect(canvas.getByRole('link', { name: 'Paste one in Fitting orders' })).toBeVisible()
        await userEvent.selectOptions(canvas.getByRole('combobox', { name: 'Fit for the Maelstrom' }), '32')
        await waitFor(() => expect(canvas.getAllByText('No price yet')[0]).toBeVisible())
    },
}

/** The pilot's lists first; the button opens the form for another. */
export const ComingBack = {
    args: { fittings: coming_back },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /80 Typhoon\s*Purchase & landed/ })).toHaveAttribute('href', '/industry/orders/901/fittings/71/')
        await expect(canvas.getByRole('link', { name: /120 Maelstrom\s*Completed/ })).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Make purchase list' }))
        await waitFor(() => expect(canvas.getByRole('heading', { name: 'You do all of this yourself' })).toBeVisible())
    },
}

export const Refused = {
    args: { fittings: owner, error: 'Pick a fit for the Maelstrom.', lines: [{ item_id: 2, quantity: 40, fitting_id: 32 }] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Pick a fit for the Maelstrom.')
        await waitFor(() => expect(canvas.getByRole('spinbutton', { name: 'How many Maelstrom, of 120' })).toHaveValue(40))
        await expect(canvas.getByRole('combobox', { name: 'Fit for the Maelstrom' })).toHaveValue('32')
    },
}
