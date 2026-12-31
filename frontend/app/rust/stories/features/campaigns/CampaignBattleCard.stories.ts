import { expect, within } from 'storybook/test'
import CampaignBattleCard from '@components/blocks/CampaignBattleCard.astro'
import { battle_feed, battle_pending, battle_report } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignBattleCard',
    component: CampaignBattleCard,
    parameters: {
        docs: {
            description: {
                component: [
                    "One battle in Recent battles on a campaign's Overview: the main system (more systems as “+N” with their names in a tooltip), when it started in EVE time, ISK destroyed, pilots, the friendly alliances that were there, and “View ›”: the battle's /brs report, made from its systems and time on first open. The system name opens it too.",
                    'Scenarios: a fight found in the killfeed, a coordinator-added report over two systems, and a report that could not be read yet.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        battle: { control: 'object', description: 'One row of `/api/campaigns/<slug>/battles`.' },
        campaign_slug: { control: 'text', description: 'The campaign, for the report link.' },
    },
    args: { battle: battle_feed, campaign_slug: 'second-providence-war' },
}

export const FoundInFeed = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'KBP7-G' })).toHaveAttribute('href', '/campaigns/second-providence-war/battles/1/report/')
        await expect(canvas.getByText('11.5B ISK')).toBeVisible()
        await expect(canvas.getByAltText('C A M E L O T')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'View the battle report for KBP7-G' })).toBeVisible()
        await expect(canvas.queryByRole('link', { name: /br\.evetools/ })).toBeNull()
    },
}

export const AddedReport = {
    args: { battle: battle_report },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('+1 system')).toHaveAttribute('data-tippy-content', 'XHQ-7V')
        await expect(canvas.getByRole('link', { name: /^View the battle report/ })).toHaveAttribute('href', `/campaigns/second-providence-war/battles/${battle_report.id}/report/`)
    },
}

export const NeedsLink = {
    args: { battle: battle_pending },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText(/Couldn't read this report/)).toBeVisible()
    },
}
