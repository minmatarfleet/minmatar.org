import { expect, within } from 'storybook/test'
import FleetSrpLosses from '@components/blocks/FleetSrpLosses.astro'
import { every_answer, guardian_loss, three_losses } from '../../../fixtures/features/srp_claims'

export default {
    title: 'Features/Fleets/FleetSrpLosses',
    component: FleetSrpLosses,
    parameters: {
        docs: {
            description: {
                component: 'What the viewer lost on a finished fleet: a card with Submit killmail while every loss can be claimed (on phones the button is in the bottom bar, FleetSrpAction), then a list of what became of each.',
            },
        },
    },
    argTypes: {
        losses: { control: 'object', description: 'The viewer\'s losses on the fleet (FleetSrpLoss).' },
        fleet_id: { control: 'number', description: 'The fleet they died in.' },
    },
    args: { fleet_id: 3788, losses: [guardian_loss] },
}

type Play = { canvasElement: HTMLElement }

export const OneLoss = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'You lost a Guardian' })).toBeVisible()
        await expect(within(canvasElement).getByText('This ship is available for reimbursement. Expires in 7 days.')).toBeVisible()
    },
}

export const SeveralLosses = {
    args: { losses: three_losses },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'You lost 3 ships' })).toBeVisible()
    },
}

export const EveryAnswer = {
    args: { losses: every_answer },
    play: async ({ canvasElement }: Play) => {
        const rows = within(canvasElement).getAllByRole('listitem')
        await expect(rows).toHaveLength(6)
        // The one still to submit is first.
        await expect(within(rows[0]).getByRole('button', { name: 'Submit killmail: Damnation' })).toBeVisible()
        await expect(within(canvasElement).getByText('Rejected: Not in the fleet when it died.')).toBeVisible()
    },
}
