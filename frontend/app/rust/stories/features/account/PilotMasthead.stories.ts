import { expect } from 'storybook/test'
import PilotMasthead from '@components/blocks/achievements/PilotMasthead.astro'
import { new_pilot, veteran } from '../../../fixtures/features/achievements'

export default {
    title: 'Features/Account/PilotMasthead',
    component: PilotMasthead,
    parameters: {
        docs: {
            description: {
                component: 'The top of `/account/` and of a pilot\'s page: portrait, positions held, name, and either how long they have flown with us or their corporation. With `stamps_href` it shows their three best stamps and leads to the rest.',
            },
        },
    },
    argTypes: {
        character_id: { control: 'number', description: 'The main character; without one there is no portrait.' },
        name: { control: 'text', description: 'The pilot\'s name.' },
        profile: { control: 'object', description: 'Their stamps and positions, or null when those didn\'t load.' },
        on_trial: { control: 'boolean', description: 'Say so above the name of a pilot with no position.' },
        corporation: { control: 'boolean', description: 'Show the corporation instead of the month they joined.' },
        stamps_href: { control: 'text', description: 'Where all the stamps are.' },
    },
    args: { character_id: 123456, name: 'Test Pilot', profile: veteran, stamps_href: '#achievements' },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('Tribe Chief · Group Chief · Strategic FC')
        await expect(canvasElement).toHaveTextContent('Flying with us since March 2024')
        await expect(canvasElement.querySelectorAll('.stamp')).toHaveLength(3)
        await expect(canvasElement.querySelector('.pilot-masthead__more')).toHaveTextContent('+7')
    },
}

export const AnotherPilot = {
    args: { corporation: true, stamps_href: undefined },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('Cinder Vanguard')
        await expect(canvasElement.querySelector('.stamp')).toBeNull()
    },
}

export const OnTrial = {
    args: { profile: new_pilot, on_trial: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('On trial')
        await expect(canvasElement.querySelector('.pilot-masthead__stamps')).toBeNull()
    },
}
