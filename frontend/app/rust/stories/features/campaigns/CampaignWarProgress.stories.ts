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
                    "The war by side on a campaign's Overview (`/campaigns/<slug>/`): ISK destroyed and lost, efficiency and battles, counted from every kill in the campaign's scope and every added battle report. Under the figures, each side as alliance logos: the first three, then +N with the rest in a tooltip. Our alliance always leads.",
                    'Scenarios: a war under way with both sides listed, and a war with nothing counted yet.',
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
        await expect(canvas.getAllByText('6.1B').length).toBeGreaterThan(0)
        await expect(canvas.getByText('57%')).toBeVisible()
        await expect(canvas.getByAltText('Minmatar Fleet Alliance')).toBeVisible()
        await expect(canvas.getByText('+1')).toBeVisible()
        await expect(canvas.getByText('+2')).toHaveAttribute('data-tippy-content', 'Pillars of Liberty, Red Alliance')
    },
}

export const NothingYet = {
    args: { war: war_empty },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('–')).toBeVisible()
        await expect(canvasElement.querySelector('.campaign-war__sides')).toBeNull()
    },
}
