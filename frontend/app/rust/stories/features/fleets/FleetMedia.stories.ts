import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetMedia from '@components/blocks/FleetMedia.astro'
import { one_of_each, plenty_shared } from '../../../fixtures/features/fleet_media'
import { combat_log, combat_log_long_name } from '../../../fixtures/features/fleets'

export default {
    title: 'Features/Fleets/FleetMedia',
    component: FleetMedia,
    parameters: {
        docs: {
            description: {
                component: 'The Media tab of a finished fleet: videos, screenshots, and how many combat logs with the ones the viewer may read inside. Six videos and three screenshots show before Show all (three and four on a phone).',
            },
        },
    },
    argTypes: {
        media: { control: 'object', description: 'What the fleet\'s pilots shared (FleetMedia).' },
        logs: { control: 'object', description: 'The combat logs the viewer may read.' },
    },
    args: { media: plenty_shared },
}

type Play = { canvasElement: HTMLElement }

export const ManyShared = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: '6 videos' })).toBeVisible()
        await expect(within(canvasElement).getByRole('heading', { name: '24 screenshots' })).toBeVisible()
        await expect(within(canvasElement).getByText('31 of 214 combat logs')).toBeVisible()
    },
}

export const ShowAll = {
    play: async ({ canvasElement }: Play) => {
        const section = within(canvasElement).getByRole('region', { name: '24 screenshots' })
        await userEvent.click(within(section).getByRole('button', { name: 'Show all' }))
        await waitFor(() => expect(section).toHaveClass('fleet-media--all'))
    },
}

export const LogsYouMayRead = {
    args: { logs: [combat_log, combat_log_long_name] },
    play: async ({ canvasElement }: Play) => {
        await userEvent.click(within(canvasElement).getByText('31 of 214 combat logs'))
        await expect(canvasElement.querySelector('details')).toHaveAttribute('open')
    },
}

export const OneOfEach = {
    args: { media: { ...one_of_each, can_share: false } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: '1 video' })).toBeVisible()
        // Nobody knows how many flew: just the count.
        await expect(within(canvasElement).getByText('1 combat log')).toBeVisible()
        await expect(within(canvasElement).queryByRole('button', { name: /Add your/ })).toBeNull()
    },
}
