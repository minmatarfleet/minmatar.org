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
                    "One battle in Recent battles on a campaign's Overview: the main system (more systems as “+N” with their names in a tooltip), when it started in EVE time, ISK destroyed, pilots, the friendly alliances that were there, and links out to br.evetools (one related page per system when the fight spread) and the battle report. There is no battle page: the system name opens the report.",
                    'Scenarios: a fight found in the killfeed, a coordinator-added report over two systems, and a report that could not be read yet.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        battle: { control: 'object', description: 'One row of `/api/campaigns/<slug>/battles`.' },
    },
    args: { battle: battle_feed },
}

export const FoundInFeed = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'KBP7-G' })).toHaveAttribute('href', battle_feed.brtools_url)
        await expect(canvas.getByText('11.5B')).toBeVisible()
        await expect(canvas.getByAltText('C A M E L O T')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'br.evetools' })).toHaveAttribute('href', battle_feed.brtools_url)
    },
}

export const AddedReport = {
    args: { battle: battle_report },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('+1 system')).toHaveAttribute('data-tippy-content', 'XHQ-7V')
        await expect(canvas.getByRole('link', { name: 'Battle report' })).toBeVisible()
        await expect(canvas.getByText('+1')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'br.evetools for XHQ-7V' })).toHaveAttribute('href', battle_report.brtools_links[1].url)
        await expect(canvas.getByRole('link', { name: 'br.evetools for KBP7-G' })).toBeVisible()
    },
}

export const NeedsLink = {
    args: { battle: battle_pending },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText(/Couldn't read this report/)).toBeVisible()
    },
}
