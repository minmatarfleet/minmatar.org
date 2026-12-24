import { expect, within } from 'storybook/test'
import FleetFightCard from '@components/blocks/FleetFightCard.astro'
import { capture_tiles, share_tiles } from '@helpers/fleet_media'
import { i18n } from '@helpers/i18n'
import { nothing_shared, plenty_shared } from '../../../fixtures/features/fleet_media'

const { t, translatePath } = i18n(new URL('https://my.minmatar.org/'))

export default {
    title: 'Features/Fleets/FleetFightCard',
    component: FleetFightCard,
    parameters: {
        docs: {
            description: {
                component: 'One card divided into pictures, each a link: what to capture before the fleet, what to share after it. The tiles come from `helpers/fleet_media.ts`.',
            },
        },
    },
    argTypes: {
        title: { control: 'text', description: 'The heading.' },
        tiles: { control: 'object', description: 'The pictures (FightTile): a link, or a partial opened in the modal.' },
        notice: { control: 'text', description: 'Beside the heading.' },
        short: { control: 'boolean', description: 'Phones show only the names, so three fit side by side.' },
    },
    args: { title: 'Share the fight', tiles: share_tiles(t, translatePath, nothing_shared), short: true },
}

type Play = { canvasElement: HTMLElement }

export const AfterTheFleet = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getAllByRole('button')).toHaveLength(3)
        await expect(within(canvasElement).queryByRole('img', { name: 'Shared' })).toBeNull()
    },
}

export const YouSharedAVideo = {
    args: { tiles: share_tiles(t, translatePath, plenty_shared) },
    play: async ({ canvasElement }: Play) => {
        const [video] = within(canvasElement).getAllByRole('button')
        await expect(within(video).getByRole('img', { name: 'Shared' })).toBeInTheDocument()
        await expect(within(canvasElement).getAllByRole('img', { name: 'Shared' })).toHaveLength(1)
    },
}

export const BeforeTheFleet = {
    args: { title: 'Capture the fight', tiles: capture_tiles(t, translatePath), notice: 'Fleet comms may be recorded and posted publicly.', short: false },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: /Video/ })).toHaveAttribute('href', expect.stringContaining('/learning/guides/record-a-fight/'))
        await expect(within(canvasElement).getByText('Fleet comms may be recorded and posted publicly.')).toBeVisible()
    },
}
