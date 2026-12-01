import { expect, within } from 'storybook/test'
import CampaignBattlesTable from '@components/blocks/CampaignBattlesTable.astro'
import { battles_typical, ensure_edge_fade } from '../../../fixtures/features/campaigns'

ensure_edge_fade()

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignBattlesTable',
    component: CampaignBattlesTable,
    parameters: {
        docs: {
            description: {
                component: [
                    "The Battles tab of `/campaigns/<slug>/`: one row per battle, newest first, with system, EVE time, pilots, ISK destroyed and links out. Battles come from the killfeed and from reports coordinators add; a report still waiting says what it needs under its name.",
                    'Scenarios: a typical list with a report over two systems and a report that could not be read, the same list for a coordinator who may remove reports (Remove asks in the confirm dialog first), and an empty list.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        battles: { control: 'object', description: 'From `/api/campaigns/<slug>/battles`.' },
        partial_url: { control: 'text', description: "The partial a report's Remove posts to; no Remove without it." },
        target: { control: 'text', description: 'What the partial re-renders.' },
    },
    args: { battles: battles_typical },
}

export const Typical = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('row')).toHaveLength(battles_typical.length + 1)
        await expect(canvas.getByText('+1 system')).toBeVisible()
        await expect(canvas.getByText(/Couldn't read this report/)).toBeVisible()
    },
}

export const Removable = {
    args: { partial_url: '/partials/campaign_battles_component?slug=war', target: '#campaign-battles' },
    play: async ({ canvasElement }: Ctx) => {
        const removable = battles_typical.filter((battle) => battle.can_remove).length
        const buttons = within(canvasElement).getAllByRole('button', { name: 'Remove' })
        await expect(buttons).toHaveLength(removable)
        await expect(buttons[0].getAttribute('x-on:click.prevent')).toMatch(/op=remove_report/)
    },
}

export const Empty = {
    args: { battles: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No battles yet.')).toBeVisible()
    },
}
