import { expect, userEvent, waitFor, within } from 'storybook/test'
import SrpOverview from '@components/blocks/SrpOverview.astro'
import { cyno_role, damage_role, support_role } from '../../../fixtures/features/srp_overview'

export default {
    title: 'Features/Fleets/SrpOverview',
    component: SrpOverview,
    parameters: {
        docs: {
            description: {
                component: 'The Overview tab of Ship Reimbursement: what SRP is, the 90 days / All time switch and a card for each fleet role (SrpRoleCard) with its ships, the share SRP covers and the ISK approved and rejected. On a phone the first card is open and the others open on tap.',
            },
        },
    },
    argTypes: {
        roles: { control: 'object', description: 'The fleet roles SRP pays for, in order (SrpRole).' },
    },
    args: { roles: [damage_role, support_role, cyno_role] },
}

type Play = { canvasElement: HTMLElement }

export const Roles = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Damage' })).toBeVisible()
        await expect(canvas.getByText('Apocalypse Navy Issue')).toBeVisible()
        await expect(canvas.getAllByText('No claims')).toHaveLength(1)
    },
}

export const AllTime = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('12B ISK')).toBeVisible()
        await userEvent.click(canvas.getByRole('radio', { name: 'All time' }))
        await waitFor(() => expect(canvas.getByText('30B ISK')).toBeVisible())
        await waitFor(() => expect(canvas.getByText('12B ISK')).not.toBeVisible())
    },
}

export const ShowAllShips = {
    args: { roles: [support_role] },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Claymore')).not.toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 6 ships' }))
        await waitFor(() => expect(canvas.getByText('Claymore')).toBeVisible())
    },
}

export const NothingCovered = {
    args: { roles: [] },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('No SRP programs.')).toBeVisible()
        await expect(within(canvasElement).queryByRole('radio')).toBeNull()
    },
}
