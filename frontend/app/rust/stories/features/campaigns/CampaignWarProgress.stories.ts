import { expect, within } from 'storybook/test'
import CampaignWarProgress from '@components/blocks/CampaignWarProgress.astro'
import { war_empty, war_typical } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignWarProgress',
    component: CampaignWarProgress,
    parameters: {
        docs: {
            description: {
                component: [
                    "The war by side on a campaign's Overview (`/campaigns/<slug>/`): ISK destroyed and lost, efficiency and battles, counted from every kill in the campaign's scope and every added battle report. Who is on each side is the Overview's Sides list, not this block.",
                    'Scenarios: a war under way, and a war with nothing counted yet.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        war: { control: 'object', description: 'From `/api/campaigns/<slug>/war`.' },
    },
    args: { war: war_typical },
}

export const UnderWay = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('6.06B ISK').length).toBeGreaterThan(0)
        await expect(canvas.getByText('57%')).toBeVisible()
        await expect(canvas.getByText('Battles')).toBeVisible()
    },
}

export const NothingYet = {
    args: { war: war_empty },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('–')).toBeVisible()
    },
}
