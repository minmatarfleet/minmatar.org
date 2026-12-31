import { expect, userEvent, waitFor, within } from 'storybook/test'
import SrpClaimForm from '@components/blocks/SrpClaimForm.astro'
import { guardian_killmail, one_module_different } from '../../../fixtures/features/srp_claims'

export default {
    title: 'Features/Fleets/SrpClaimForm',
    component: SrpClaimForm,
    parameters: {
        docs: {
            description: {
                component: 'The claim for one killmail, in the site-wide modal: what the site checked, what happened, and an optional combat log. A killmail SRP can\'t pay for says why instead of showing the form.',
            },
        },
    },
    argTypes: {
        killmail: { control: 'object', description: 'KillmailResolve, resolved against the fleet.' },
        fleet_id: { control: 'number', description: 'The fleet the claim is for.' },
        external_killmail_link: { control: 'text', description: 'The killmail link the claim is saved with.' },
    },
    args: { killmail: guardian_killmail, fleet_id: 3788, external_killmail_link: 'https://zkillboard.com/kill/131000001/' },
}

type Play = { canvasElement: HTMLElement }

export const FleetFit = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fleet\'s fit')).toBeVisible()
        await expect(canvas.getByRole('textbox', { name: 'What happened?' })).toBeRequired()
        await expect(canvas.getByRole('button', { name: /^Submit for 300M\sISK$/ })).toBeEnabled()
    },
}

export const DifferentFit = {
    args: { killmail: { ...guardian_killmail, fleet_check: { in_fleet: true, problem: null, fit_check: one_module_different } } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('One module is different')).toBeVisible()
        await expect(within(canvasElement).getByText('Damage Control II')).toBeVisible()
    },
}

export const WithCombatLog = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const log = new File(['[ 2026.12.20 19:31:02 ] (combat) hit\n[ 2026.12.20 19:49:00 ] (combat) hit\n'], 'log.txt', { type: 'text/plain' })
        await userEvent.upload(canvasElement.querySelector('input[type="file"]') as HTMLInputElement, log)
        await waitFor(() => expect(canvas.getByText('Combat log, 19:31 to 19:49')).toBeVisible())
    },
}

export const NotSubmittedInTime = {
    args: { killmail: { ...guardian_killmail, expired: true } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Not submitted in time.')).toBeVisible()
        await expect(canvasElement.querySelector('form')).toBeNull()
    },
}
