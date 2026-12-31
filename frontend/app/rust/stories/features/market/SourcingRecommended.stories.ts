import { expect, screen, userEvent, waitFor, within } from 'storybook/test'
import SourcingRecommended from '@components/blocks/sourcing/SourcingRecommended.astro'
import { manage } from '../../../fixtures/features/sourcing'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/SourcingRecommended',
    component: SourcingRecommended,
    parameters: {
        docs: { description: { component: 'Fitting orders › Sourcing: parts to buy ahead, and the dialog that posts them to pilots.' } },
    },
    argTypes: {
        manage: { control: 'object', description: '`SourcingManage`: the recommendations and what can still be promised.' },
        url: { control: 'text', description: 'The Sourcing partial.' },
    },
    args: { manage, url: '/partials/sourcing_component/' },
}

const open_dialog = async (canvasElement: HTMLElement) => {
    await userEvent.click(await within(canvasElement).findByRole('button', { name: 'Post to pilots' }))
    const dialog = await screen.findByRole('dialog')
    // The dialog fades in: nothing in it is visible until then.
    await waitFor(() => expect(within(dialog).getByRole('heading', { name: 'Post to pilots' })).toBeVisible())
    return dialog
}

export const Recommended = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('367M ISK')).toBeVisible()
        await expect(canvas.getAllByText('Substituted in 5 of 6 orders')[0]).toBeInTheDocument()
        await userEvent.click(canvas.getAllByText('Centum A-Type Kinetic Energized Membrane')[0])
        await waitFor(() => expect(canvas.getByText('38,600,000')).toBeVisible())
    },
}

export const Post = {
    play: async ({ canvasElement }: Ctx) => {
        const dialog = within(await open_dialog(canvasElement))
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Post 3 items' })).toBeEnabled())
        await userEvent.click(dialog.getByRole('button', { name: 'Take off Large Thermal Armor Reinforcer I' }))
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Post 2 items' })).toBeEnabled())
        await expect(dialog.getByText('1.46B ISK')).toBeVisible()
        await userEvent.clear(dialog.getByRole('spinbutton', { name: 'Amount of Republic Fleet EM Armor Hardener' }))
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Post 2 items' })).toBeDisabled())
    },
}

export const TooMuchToPromise = {
    args: { manage: { ...manage, room_isk: 1_000_000_000 } },
    play: async ({ canvasElement }: Ctx) => {
        const dialog = within(await open_dialog(canvasElement))
        await waitFor(() => expect(dialog.getByText('Over the 1B ISK we can still promise. Post less.')).toBeVisible())
        await expect(dialog.getByRole('button', { name: 'Post 3 items' })).toBeDisabled()
    },
}

export const NoContractAccess = {
    args: { manage: { ...manage, can_post: false } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Give access' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Post to pilots' })).toBeNull()
    },
}
