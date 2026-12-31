import { expect, within } from 'storybook/test'
import CampaignBattleHeadliners from '@components/blocks/CampaignBattleHeadliners.astro'
import { battle_major, battle_mixed, battle_sides_unknown } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignBattleHeadliners',
    component: CampaignBattleHeadliners,
    parameters: {
        docs: {
            description: {
                component: [
                    "Largest battles on the campaign Battles tab's Default view: up to three cards, our biggest battles by ISK we destroyed. Each has when it was, MAJOR at 10B+, ISK we destroyed (its tooltip: everything lost there), the systems, pilots with the odds bar, a bar of our share of the ISK lost, tags, our logos and “View ›”, the battle's report. The cards leave the tab while a filter is on.",
                    'Scenarios: three battles of different sizes, one Major battle alone, and a battle whose report is made on first open. With no battles it renders nothing.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        battles: { control: 'object', description: "The stats' `largest`, biggest first." },
        campaign_slug: { control: 'text', description: "The campaign, for each battle's report link." },
    },
    args: { campaign_slug: 'second-providence-war', battles: [battle_major, battle_sides_unknown, battle_mixed] },
}

export const ThreeBattles = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Largest battles' })).toBeVisible()
        await expect(canvasElement.querySelectorAll('.campaign-battle-headliner')).toHaveLength(3)
        await expect(canvas.getByText('52.3B ISK')).toHaveAttribute('data-tippy-content', '71.4B\u00a0ISK lost there in all, both sides')
    },
}

export const OneMajor = {
    args: { battles: [battle_major] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Major')).toBeVisible()
        await expect(canvas.getByRole('img', { name: /^52\.3B\sISK we destroyed of 71\.4B\sISK lost there$/ })).toBeVisible()
    },
}

export const ReportOnFirstOpen = {
    args: { battles: [battle_sides_unknown] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /^View the battle report/ })).toHaveAttribute('href', '/campaigns/second-providence-war/battles/23/report/')
        await expect(canvas.queryByRole('button', { name: /Sides unknown/ })).toBeNull()
        await expect(canvas.queryByText('Major')).toBeNull()
    },
}
