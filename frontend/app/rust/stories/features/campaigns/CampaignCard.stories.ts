import { expect, within } from 'storybook/test'
import CampaignCard from '@components/blocks/CampaignCard.astro'
import {
    active_enlisted,
    active_faction_warfare,
    active_strategic,
    bare_campaign,
    completed_campaign,
    launching_campaign,
    long_name_campaign,
    upcoming_campaign,
    undisclosed_campaign,
} from '../../../fixtures/features/campaigns'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Campaigns/CampaignCard',
    component: CampaignCard,
    decorators: [(Story: () => string) => `<div style="max-width: 24rem">${Story()}</div>`],
    parameters: {
        docs: {
            description: {
                component: [
                    'The picture card for one campaign on the campaigns list (`/campaigns/`). It shows the kind (Faction Warfare or Strategic), an Enlisted tag when the pilot has joined, the run dates, the name and tagline. The whole card is the link, with a cue bottom right. An upcoming card also lists the sides; a live one leaves them to the campaign page.',
                    'Scenarios: an active Faction Warfare campaign, one the pilot is enlisted in, a strategic campaign against Snuffed Out, an upcoming card (no link, a countdown instead of dates), a completed one (the past-campaign card: ISK destroyed and View report, like the campaign reports beside it), one past its end before it is marked completed, and edge cases with very long text and no tagline or sides.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        campaign: { control: 'object', description: 'The campaign list item from `/api/campaigns`.' },
        index: { control: 'number', description: 'Position in the list; unused by the markup.' },
    },
    args: { campaign: active_faction_warfare },
}

export const Active = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Amamake Defense' })).toBeVisible()
        await expect(canvas.getByText('Faction Warfare')).toBeVisible()
        await expect(canvas.queryByText('Enlisted')).toBeNull()
        await expect(canvas.getByText('Keep Amamake free and the complexes cycling.')).toBeVisible()
        // Live cards leave the sides to the campaign page.
        await expect(canvas.queryByText(/Against Amarr Empire/)).toBeNull()
        const links = canvas.getAllByRole('link')
        for (const link of links) await expect(link).toHaveAttribute('href', '/campaigns/amamake-defense/')
        // The whole card is the link, with a cue bottom right (#3226).
        await expect(canvas.getAllByRole('link')).toHaveLength(1)
        await expect(canvas.getByText('View campaign →')).toBeVisible()
        await expect(canvas.queryByText('Destroyed')).toBeNull()
    },
}

export const Enlisted = {
    args: { campaign: active_enlisted },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Auga Offensive' })).toBeVisible()
        await expect(canvas.getByText('Enlisted')).toBeVisible()
        await expect(canvas.getByRole('link')).toHaveAttribute('href', '/campaigns/auga-offensive/')
    },
}

export const Strategic = {
    args: { campaign: active_strategic },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Strategic')).toBeVisible()
        await expect(canvas.queryByText(/Against SNUFF/)).toBeNull()
    },
}

export const Upcoming = {
    args: { campaign: upcoming_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Huola Recapture' })).toBeVisible()
        await expect(canvas.getByText(/Starts in \d+ Days? · /)).toBeVisible()
        // The page counts down to the start and holds the Enlist bar.
        // The whole card is the link, with a cue bottom right (#3226).
        await expect(canvas.getAllByRole('link')).toHaveLength(1)
        await expect(canvas.getByText('View campaign →')).toBeVisible()
    },
}

export const UpcomingUndisclosed = {
    args: { campaign: undisclosed_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Upcoming Campaign' })).toBeVisible()
        await expect(canvas.getByText('Coming soon')).toBeVisible()
        await expect(canvas.queryByText('Strategic')).toBeNull()
        await expect(canvas.getByRole('link')).toHaveAttribute('href', '/campaigns/a1b2c3d4e5f6/')
    },
}

export const LaunchingSoon = {
    args: { campaign: launching_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/^Launching soon · /)).toBeVisible()
    },
}

export const Completed = {
    args: { campaign: completed_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Amamake Defense (October)' })).toBeVisible()
        await expect(canvas.getByText('Enlisted')).toBeVisible()
        // Finished: the past-campaign card, with what it destroyed and a report link.
        await expect(canvas.getByText('Destroyed')).toBeVisible()
        await expect(canvas.getByText(/^512,000,000,000\sISK$/)).toBeVisible()
        await expect(canvas.queryByText('View campaign →')).toBeNull()
        await expect(canvas.getByText('View report →')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Amamake Defense (October)' })).toHaveAttribute('href', '/campaigns/amamake-defense-october/')
    },
}

export const PastItsEnd = {
    args: { campaign: { ...active_faction_warfare, end_at: new Date(Date.now() - 86_400_000).toISOString() } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // Still marked active, but its end has passed: it already reads as finished.
        await expect(canvas.getByText('Destroyed')).toBeVisible()
        await expect(canvas.getByText('View report →')).toBeVisible()
    },
}

export const LongText = {
    args: { campaign: long_name_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: /Grand Combined Minmatar/ })).toBeVisible()
        await expect(canvas.queryByText(/Against The Imperial Amarrian Domain/)).toBeNull()
    },
}

export const NoTaglineNoSides = {
    args: { campaign: bare_campaign },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Bare Campaign' })).toBeVisible()
        await expect(canvasElement.querySelector('.campaign-card-tagline')).toBeNull()
        // The whole card is the link, with a cue bottom right (#3226).
        await expect(canvas.getAllByRole('link')).toHaveLength(1)
        await expect(canvas.getByText('View campaign →')).toBeVisible()
    },
}
