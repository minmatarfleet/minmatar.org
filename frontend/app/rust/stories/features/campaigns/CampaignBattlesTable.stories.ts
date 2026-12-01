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
                    'Scenarios: a typical list with a report over two systems and a report that could not be read, and an empty list.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        battles: { control: 'object', description: 'From `/api/campaigns/<slug>/battles`.' },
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

export const Empty = {
    args: { battles: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No battles yet.')).toBeVisible()
    },
}
