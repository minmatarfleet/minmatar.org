import { expect, within } from 'storybook/test'
import KeepReading from '@components/blocks/guides/KeepReading.astro'

export default {
    title: 'Features/Content/KeepReading',
    component: KeepReading,
    parameters: {
        docs: {
            description: {
                component: 'The Learning Center\'s way back into a guide for a pilot on trial: the guide they stopped in, the part they read next, and how far they are on the bottom edge. The page renders it only when a Start here guide is part read (`get_new_pilot_reading`).',
            },
        },
    },
    argTypes: {
        reading: { control: 'object', description: 'From `get_new_pilot_reading` in `@helpers/guides/reading`.' },
    },
    args: {
        reading: {
            title: 'New Player Fleet Guide',
            next_part: 'Joining a fleet',
            path: '/learning/guides/new-player-fleet-guide/#joining-a-fleet',
            percent: 40,
            image: '/images/guides/tiles/new-player-fleet-guide.webp',
        },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'New Player Fleet Guide' })).toBeVisible()
        await expect(canvas.getByText('Next: Joining a fleet')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Keep reading' })).toHaveAttribute('href', '/learning/guides/new-player-fleet-guide/#joining-a-fleet')
        await expect(canvas.getByText('40% read')).toBeInTheDocument()
    },
}

// A long guide and part name wrap instead of pushing the button out.
export const LongNames = {
    args: {
        reading: {
            title: 'Trial, SRP and getting help in your first weeks with the fleet',
            next_part: 'What the ship replacement program pays for, and what to do when it says no',
            path: '/learning/guides/onboarding-trial-srp-help/#srp',
            percent: 33,
            image: '/images/guides/tiles/onboarding-trial-srp-help.webp',
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Keep reading' })).toBeVisible()
    },
}
