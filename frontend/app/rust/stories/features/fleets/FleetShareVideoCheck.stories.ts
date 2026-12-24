import { expect, within } from 'storybook/test'
import FleetShareVideoCheck from '@components/blocks/FleetShareVideoCheck.astro'

export default {
    title: 'Features/Fleets/FleetShareVideoCheck',
    component: FleetShareVideoCheck,
    parameters: {
        docs: { description: { component: 'What we found at a pasted YouTube link: the video, or why it can\'t be shared.' } },
    },
    argTypes: {
        video: { control: 'object', description: 'The video, with its title when YouTube told us.' },
        refusal: { control: 'text', description: '`private` when YouTube won\'t show it; any other text is shown as it is.' },
    },
    args: { video: { video_id: 'k3Fq8Zt1xLw', title: 'Huola ihub, Apocalypse point of view' } },
}

type Play = { canvasElement: HTMLElement }

export const Found = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Huola ihub, Apocalypse point of view')).toBeVisible()
        await expect(within(canvasElement).queryByRole('alert')).toBeNull()
    },
}

export const PrivateVideo = {
    args: { video: null, refusal: 'private' },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('We can\'t open this video')
        await expect(within(canvasElement).getByRole('alert')).toHaveAttribute('data-private')
    },
}

export const Refused = {
    args: { video: null, refusal: 'This video is already on the fleet.' },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('This video is already on the fleet.')
        await expect(within(canvasElement).getByRole('alert')).not.toHaveAttribute('data-private')
    },
}
