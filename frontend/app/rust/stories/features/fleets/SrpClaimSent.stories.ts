import { expect, within } from 'storybook/test'
import SrpClaimSent from '@components/blocks/SrpClaimSent.astro'
import { guardian_killmail } from '../../../fixtures/features/srp_claims'

export default {
    title: 'Features/Fleets/SrpClaimSent',
    component: SrpClaimSent,
    parameters: {
        docs: { description: { component: 'After a claim is saved: what was submitted, and the code and shop that help pay for SRP.' } },
    },
    argTypes: { killmail: { control: 'object', description: 'The killmail that was claimed (KillmailResolve).' } },
    args: { killmail: guardian_killmail },
}

export const Sent = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText('300M ISK for your Guardian. The SRP team has it.')).toBeVisible()
        await expect(within(canvasElement).getByRole('link', { name: 'Buy PLEX' })).toBeVisible()
    },
}
