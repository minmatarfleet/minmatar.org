import { expect, within } from 'storybook/test'
import CampaignStructureLossList from '@components/blocks/CampaignStructureLossList.astro'
import { structure_losses_page, structure_losses_short } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignStructureLossList',
    component: CampaignStructureLossList,
    parameters: {
        docs: {
            description: {
                component: [
                    "Every structure the other side lost in a campaign's area, newest first: the Structures filter on the campaign's Activity tab, opened from the Overview's \"All structures\". Each structure is a `CampaignStructureLossCard`: system, EVE time, render, ISK, type and owner, and Killed by Us or Third parties, linking to zKillboard.",
                    'The list pages in 25s: while a page comes back full, a last slot loads the next page when it scrolls into view and replaces itself with that page\'s cards (rendered with `page_only`).',
                    'Scenarios: a full first page with more to load, a short last page, and a campaign where no structure has died yet.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        losses: { control: 'object', description: 'Rows of `/api/campaigns/<slug>/structure-losses`.' },
        next_url: { control: 'text', description: 'The next page; while set, a last slot loads it on reveal.' },
        page_only: { control: 'boolean', description: 'A later page: only its cards and next slot, without the grid.' },
    },
    args: { losses: structure_losses_short },
}

export const FullPageWithMore = {
    args: {
        losses: structure_losses_page,
        next_url: '/partials/campaign_battles_component?slug=providence-war&kind=structures&offset=25',
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.campaign-structure-card')).toHaveLength(25)
        await expect(canvas.getByText('Loading older structures…')).toBeInTheDocument()
        const more = canvasElement.querySelector('.campaign-structure-list__more')
        await expect(more).toHaveAttribute('hx-get', '/partials/campaign_battles_component?slug=providence-war&kind=structures&offset=25')
    },
}

export const LastPage = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.campaign-structure-card')).toHaveLength(3)
        await expect(canvas.getByText('Fortizar · CVA')).toBeVisible()
        await expect(canvas.getByText('Third parties')).toHaveAttribute('data-by', 'third_party')
        await expect(canvasElement.querySelector('.campaign-structure-list__more')).toBeNull()
    },
}

export const NoStructuresYet = {
    args: { losses: [] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No structures lost yet.')).toBeVisible()
        await expect(canvasElement.querySelector('.campaign-structure-card')).toBeNull()
    },
}
