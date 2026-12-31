import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetSrpClaim from '@components/blocks/FleetSrpClaim.astro'
import { claims, guardian_claim } from '../../../fixtures/features/srp_claims'

export default {
    title: 'Features/Fleets/FleetSrpClaim',
    component: FleetSrpClaim,
    parameters: {
        docs: { description: { component: 'One claim in the site-wide modal, for whoever decides it: the site\'s checks, the pilot\'s words and combat log, then Approve (SRP team only) and Reject with a reason (the fleet\'s FC too).' } },
    },
    argTypes: {
        fleet_id: { control: 'number', description: 'The fleet.' },
        request: { control: 'object', description: 'The claim (SRP).' },
        can_approve: { control: 'boolean', description: 'The viewer is on the SRP team.' },
    },
    args: { fleet_id: 3788, request: guardian_claim, can_approve: true },
}

type Play = { canvasElement: HTMLElement }

export const SrpTeam = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: /^Approve 300M\sISK$/ })).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Reject' }))
        const reason = await canvas.findByRole('textbox', { name: /Reason/ })
        await waitFor(() => expect(reason).toBeVisible())
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Reject' })).toBeDisabled())
        await userEvent.type(reason, 'Wrong refit for this fleet.')
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Reject' })).toBeEnabled())
    },
}

export const FleetCommander = {
    args: { can_approve: false },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('button', { name: /Approve/ })).toBeNull()
        await expect(within(canvasElement).getByRole('button', { name: 'Reject' })).toBeVisible()
    },
}

export const Rejected = {
    args: { request: claims[2] },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText(/Wrong refit for this fleet\./)).toBeVisible()
    },
}
