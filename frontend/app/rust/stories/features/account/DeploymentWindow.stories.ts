import { expect } from 'storybook/test'
import DeploymentWindow from '@components/blocks/achievements/DeploymentWindow.astro'
import { deployment_detail } from '../../../fixtures/features/achievements'

export default {
    title: 'Features/Account/DeploymentWindow',
    component: DeploymentWindow,
    parameters: {
        docs: {
            description: {
                component: 'What opens from a deployment stamp: the pilot\'s days, fleets and kills there, and the ten who fought the most days. Each name leads to that pilot\'s page.',
            },
        },
    },
    argTypes: {
        deployment: { control: 'object', description: 'One pilot\'s record in one deployment.' },
        character_id: { control: 'number', description: 'The pilot whose stamp was opened; their row is marked.' },
    },
    args: { deployment: deployment_detail, character_id: 123456 },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // It closed at downtime on 1 July, so it is all one month.
        await expect(canvasElement.querySelector('header p')).toHaveTextContent(/^Jun 2026$/)
        await expect(canvasElement).toHaveTextContent('of 21 fleets')
        await expect(canvasElement.querySelectorAll('.is-pilot')).toHaveLength(1)
        await expect(canvasElement.querySelector('.is-pilot a')).toHaveAttribute('href', '/alliance/pilots/123456/')
    },
}

export const OutsideTheTopTen = {
    args: { deployment: { ...deployment_detail, rank: 44, days: 1 }, character_id: 555 },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('.is-pilot')).toBeNull()
        await expect(canvasElement.querySelector('.stamp__mark')).toBeNull()
    },
}

export const SomeoneWhoLeft = {
    args: { deployment: { ...deployment_detail, top: [] } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('of 21 fleets')
        await expect(canvasElement).not.toHaveTextContent('Most days fought')
    },
}
