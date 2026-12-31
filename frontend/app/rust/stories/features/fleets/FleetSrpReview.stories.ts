import { expect, within } from 'storybook/test'
import FleetSrpReview from '@components/blocks/FleetSrpReview.astro'
import { claims } from '../../../fixtures/features/srp_claims'

export default {
    title: 'Features/Fleets/FleetSrpReview',
    component: FleetSrpReview,
    parameters: {
        docs: { description: { component: 'Every SRP claim on a fleet, for its FC and the SRP team: those waiting first, with what they add up to. A row opens the claim (FleetSrpClaim).' } },
    },
    argTypes: {
        fleet_id: { control: 'number', description: 'The fleet.' },
        requests: { control: 'object', description: 'The fleet\'s claims (SRP).' },
    },
    args: { fleet_id: 3788, requests: claims },
}

type Play = { canvasElement: HTMLElement }

export const Waiting = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: /^2 claims, 625M\sISK$/ })).toBeVisible()
        await expect(within(canvasElement).getByText('Guardian · Different fit')).toBeVisible()
    },
}

export const Empty = {
    args: { requests: [] },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryAllByRole('listitem')).toHaveLength(0)
        await expect(within(canvasElement).getByRole('heading', { name: 'SRP claims' })).toBeVisible()
    },
}
