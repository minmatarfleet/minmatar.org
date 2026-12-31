import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetKillFeed from '@components/blocks/FleetKillFeed.astro'
import { fleet_kills } from '../../../fixtures/features/fleet_kill_feed'

export default {
    title: 'Features/Fleets/FleetKillFeed',
    component: FleetKillFeed,
    parameters: {
        docs: {
            description: {
                component: 'Every killmail of a finished fleet, oldest first. `FilterChip`s narrow the rows to kills or losses in the page.',
            },
        },
    },
    argTypes: {
        fleet_kills: { control: 'object', description: 'The fleet and its killmails (FleetKills).' },
        rounds: { control: 'object', description: 'The fleet\'s fights, to tag each killmail with its engagement.' },
        public_view: { control: 'boolean', description: 'On the public page itself: no link back to it.' },
    },
    args: { fleet_kills, fleet_id: 501, rounds: [] },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'All 3' })).toHaveClass('filter-chip', 'is-active')
        await expect(canvas.getByRole('button', { name: 'Losses 1' })).not.toHaveClass('is-active')
        await expect(canvas.getByRole('link', { name: /Public page/ })).toHaveAttribute('href', '/fleets/501/kills')
    },
}

export const OnlyLosses = {
    tags: ['browser'],
    play: async ({ canvasElement }: Play) => {
        const losses = within(canvasElement).getByRole('button', { name: 'Losses 1' })
        await userEvent.click(losses)
        await waitFor(() => expect(losses).toHaveAttribute('aria-pressed', 'true'))
        await expect(losses).toHaveClass('is-active')
        // The rows hide a moment after the chip changes.
        const shown = () => Array.from(canvasElement.querySelectorAll('li')).filter((row) => row.style.display !== 'none')
        await waitFor(() => expect(shown()).toHaveLength(1))
    },
}

export const PublicPage = {
    args: { public_view: true },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('link', { name: /Public page/ })).toBeNull()
    },
}
