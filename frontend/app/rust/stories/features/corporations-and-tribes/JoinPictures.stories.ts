import { expect } from 'storybook/test'
import JoinPictures from '@components/blocks/associates/JoinPictures.astro'
import { boreal } from '../../../fixtures/features/associates'

export default {
    title: 'Features/Corporations and tribes/JoinPictures',
    component: JoinPictures,
    parameters: {
        docs: { description: { component: 'A corporation on its way into Associates. The arrow is dashed until EVE has accepted it.' } },
    },
    argTypes: { corporation_id: { control: 'number' }, accepted: { control: 'boolean' } },
    args: { corporation_id: boreal.corporation_id, accepted: false },
}

const arrow = (canvas: HTMLElement) => canvas.querySelector('svg path')

export const OnItsWay = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(arrow(canvasElement)).toHaveAttribute('stroke-dasharray')
    },
}

export const Accepted = {
    args: { accepted: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(arrow(canvasElement)).not.toHaveAttribute('stroke-dasharray')
    },
}
