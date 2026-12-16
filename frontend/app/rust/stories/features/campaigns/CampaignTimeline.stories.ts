import { expect, within } from 'storybook/test'
import CampaignTimeline from '@components/blocks/CampaignTimeline.astro'
import { campaign_phases } from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignTimeline',
    component: CampaignTimeline,
    parameters: {
        docs: {
            description: {
                component: [
                    'The phases of a campaign in its Overview briefing, set in Settings › Basics › Timeline. The phases that led up to the campaign come first; the last phase is the campaign itself and runs on its start and end (shown with EVE times). The phase running now gets a red dot and a Now tag.',
                    'Scenarios: the war running now, a lead-up phase running now, and only the campaign phase.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        phases: { control: 'object', description: 'The phases, oldest first, as the campaign detail sends them (`phases`).' },
        now: { control: 'date', description: 'The time that decides which phase is Now; defaults to the request time.' },
    },
    args: { phases: campaign_phases, now: new Date('2026-12-16T12:00:00Z') },
}

export const WarRunningNow = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('listitem')).toHaveLength(3)
        await expect(canvas.getByRole('heading', { name: 'FL33T declares war on Providence' })).toBeVisible()
        const now = canvasElement.querySelector('.is-now') as HTMLElement
        await expect(within(now).getByText('Now')).toBeVisible()
        await expect(within(now).getByText(/18:00 EVE/)).toBeVisible()
        await expect(canvasElement.querySelectorAll('.is-now')).toHaveLength(1)
    },
}

export const LeadUpRunningNow = {
    args: { now: new Date('2026-11-10T12:00:00Z') },
    play: async ({ canvasElement }: Ctx) => {
        const now = canvasElement.querySelector('.is-now') as HTMLElement
        await expect(within(now).getByRole('heading', { name: 'FL33T probes Providence' })).toBeVisible()
    },
}

export const OnlyTheCampaign = {
    args: { phases: campaign_phases.slice(2) },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('listitem')).toHaveLength(1)
        await expect(canvas.getByText('The deployment begins.')).toBeVisible()
    },
}
