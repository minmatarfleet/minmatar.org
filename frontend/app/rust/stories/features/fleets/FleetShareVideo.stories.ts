import { expect, waitFor, within } from 'storybook/test'
import FleetShareVideo from '@components/blocks/FleetShareVideo.astro'

export default {
    title: 'Features/Fleets/FleetShareVideo',
    component: FleetShareVideo,
    parameters: {
        docs: { description: { component: 'The dialog that shares a YouTube video from a fleet. The link is checked as it is pasted (FleetShareVideoCheck).' } },
    },
    argTypes: { fleet_id: { control: 'number', description: 'The fleet it goes on.' } },
    args: { fleet_id: 3809 },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByLabelText('YouTube link')).toBeRequired()
        await expect(within(canvasElement).getAllByRole('listitem')).toHaveLength(4)
        await expect(within(canvasElement).getByRole('button', { name: 'Share video' })).toBeVisible()
    },
}

/** YouTube wouldn't show the video: the tips give way to how to fix it. */
export const AfterAPrivateVideo = {
    play: async ({ canvasElement }: Play) => {
        const check = canvasElement.querySelector('#fleet-share-check')!
        check.innerHTML = '<p role="alert" data-private>We can\'t open this video</p>'
        check.dispatchEvent(new CustomEvent('htmx:after-swap', { bubbles: true }))
        await waitFor(() => expect(canvasElement).toHaveTextContent('Try again'))
    },
}
