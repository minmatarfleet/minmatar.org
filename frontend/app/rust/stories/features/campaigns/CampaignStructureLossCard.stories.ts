import { expect, within } from 'storybook/test'
import CampaignStructureLossCard from '@components/blocks/CampaignStructureLossCard.astro'
import { structure_loss_ours, structure_loss_third_party, structure_loss_unknown_owner } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignStructureLossCard',
    component: CampaignStructureLossCard,
    parameters: {
        docs: {
            description: {
                component: [
                    "One structure the other side lost, under Recent structures on a campaign's Overview: the system, when it died in EVE time, the structure's render, its ISK value, type and owner, and who killed it. Us means a pilot on our side was on the killmail; Third parties means nobody on our side was, and it doesn't count toward ISK destroyed. The footer links to the killmail on zKillboard.",
                    'Scenarios: a Fortizar we killed, an Astrahus a third party killed, and a mail without a known system, type or owner.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        loss: { control: 'object', description: 'One row of `/api/campaigns/<slug>/structure-losses`.' },
    },
    args: { loss: structure_loss_ours },
}

export const KilledByUs = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('G-5EN2')).toBeVisible()
        await expect(canvas.getByText('13.4B ISK')).toBeVisible()
        await expect(canvas.getByText('Fortizar · CVA')).toBeVisible()
        await expect(canvas.getByText('Us')).toHaveAttribute('data-by', 'us')
        await expect(canvas.getByRole('link', { name: 'zKillboard' })).toHaveAttribute('href', structure_loss_ours.zkillboard_url)
    },
}

export const KilledByThirdParties = {
    args: { loss: structure_loss_third_party },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Astrahus · CVA')).toBeVisible()
        await expect(canvas.getByText('Third parties')).toHaveAttribute('data-by', 'third_party')
    },
}

export const UnknownStructure = {
    args: { loss: structure_loss_unknown_owner },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('30003730')).toBeVisible()
        await expect(canvasElement.querySelector('img')).toBeNull()
        await expect(canvasElement.querySelector('.campaign-structure-card__blank')).not.toBeNull()
    },
}
