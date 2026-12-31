import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import SourcingNeeded from '@components/blocks/sourcing/SourcingNeeded.astro'
import { pilot } from '../../../fixtures/features/sourcing'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/SourcingNeeded',
    component: SourcingNeeded,
    parameters: {
        docs: { description: { component: 'Fitting orders › Sourcing: items any signed-in pilot can claim, and the claim dialog.' } },
    },
    argTypes: {
        state: { control: 'object', description: '`SourcingState`: the items, and what the pilot can still claim.' },
        url: { control: 'text', description: 'The Sourcing partial.' },
    },
    args: { state: pilot, url: '/partials/sourcing_component/' },
}

const claim = async (canvasElement: HTMLElement, name: string) => {
    const row = within(canvasElement).getByRole('group', { name })
    await userEvent.click(await within(row).findByRole('button', { name: `Claim ${name}` }))
    const dialog = within(await screen.findByRole('dialog'))
    // The dialog fades in: nothing in it is visible until then.
    await waitFor(() => expect(dialog.getByRole('heading', { name })).toBeVisible())
    return dialog
}

export const Claim = {
    play: async ({ canvasElement }: Ctx) => {
        const dialog = await claim(canvasElement, 'Large Thermal Armor Reinforcer I')
        const amount = dialog.getByRole('spinbutton', { name: 'Amount' })
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Claim 60' })).toBeEnabled())
        await expect(dialog.getByText('402M ISK')).toBeVisible()
        await userEvent.clear(amount)
        await userEvent.type(amount, '10')
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Claim 10' })).toBeEnabled())
        await expect(dialog.getByText('66.9M ISK')).toBeVisible()
        await userEvent.type(amount, '0')
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Claim' })).toBeDisabled())
    },
}

export const LessThanNeeded = {
    args: { state: { ...pilot, room_isk: 400_000_000 } },
    play: async ({ canvasElement }: Ctx) => {
        const dialog = await claim(canvasElement, 'Centum A-Type Kinetic Energized Membrane')
        await expect(dialog.getByText('You can claim up to 10 for now.')).toBeVisible()
        await expect(dialog.getByRole('button', { name: 'Claim 10' })).toBeEnabled()
    },
}

export const AtTheLimit = {
    args: { state: { ...pilot, room_isk: 0 } },
    play: async ({ canvasElement }: Ctx) => {
        const dialog = await claim(canvasElement, 'Republic Fleet EM Armor Hardener')
        await expect(dialog.getByText('Your unpaid claims are at the limit. Deliver some first.')).toBeVisible()
    },
}

export const NoAccess = {
    args: { state: { ...pilot, has_access: false } },
    play: async ({ canvasElement }: Ctx) => {
        const dialog = await claim(canvasElement, 'Republic Fleet EM Armor Hardener')
        await expect(dialog.getByRole('link', { name: 'Give access' })).toBeVisible()
        await expect(dialog.queryByRole('spinbutton')).toBeNull()
    },
}
