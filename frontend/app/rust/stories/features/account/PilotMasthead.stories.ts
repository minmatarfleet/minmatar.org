import { expect } from 'storybook/test'
import PilotMasthead from '@components/blocks/achievements/PilotMasthead.astro'
import { new_pilot, veteran } from '../../../fixtures/features/achievements'

export default {
    title: 'Features/Account/PilotMasthead',
    component: PilotMasthead,
    parameters: {
        docs: {
            description: {
                component: 'The first line under the title of a pilot\'s page: positions held and their corporation.',
            },
        },
    },
    argTypes: {
        profile: { control: 'object', description: 'Their positions and corporation, or null when those didn\'t load.' },
    },
    args: { profile: veteran },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('Tribe Chief · Group Chief · Strategic FC')
        await expect(canvasElement).toHaveTextContent('Cinder Vanguard')
    },
}

export const NoPosition = {
    args: { profile: new_pilot },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('Pilot')
    },
}

export const NotLoaded = {
    args: { profile: null },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('Pilot')
    },
}
