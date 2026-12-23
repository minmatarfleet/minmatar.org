import { expect } from 'storybook/test'
import AchievementSheets from '@components/blocks/achievements/AchievementSheets.astro'
import { few_stamps, new_pilot, veteran } from '../../../fixtures/features/achievements'

export default {
    title: 'Features/Account/AchievementSheets',
    component: AchievementSheets,
    parameters: {
        docs: {
            description: {
                component: 'Every stamp a pilot has earned, on a sheet for each kind, with cards for the positions they hold. It fills the Achievements tab on `/account/` and a pilot\'s page. A deployment stamp opens its window. The pictures are in `public/images/achievements/` and picked by `src/data/achievements/stamps.ts`.',
            },
        },
    },
    argTypes: {
        profile: { control: 'object', description: 'The pilot\'s stamps and positions, as the API sends them.' },
        own: { control: 'boolean', description: 'The pilot looking at their own: with no stamps they see how to earn the first.' },
        can_fly: { control: 'boolean', description: 'They can open our fleets. Without that, the first step is finding a corporation.' },
    },
    args: { profile: veteran, own: true, can_fly: true },
}

const headings = (canvas: HTMLElement) => [...canvas.querySelectorAll('.stamp-sheet h2')].map((heading) => heading.textContent)

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(headings(canvasElement)).toEqual(['Deployments', 'Fleet roles', 'Weekly tops'])
        await expect(canvasElement.querySelectorAll('.administration-card')).toHaveLength(3)
        // A top ten place is first, and the only one with a rank.
        const deployments = canvasElement.querySelectorAll('.stamp-sheet--red .stamp-sheet-item')
        await expect(deployments[0]).toHaveTextContent('6 days')
        await expect(deployments[0]).toHaveTextContent('2nd of 200')
        await expect(canvasElement.querySelectorAll('.stamp-sheet--red .stamp__mark')).toHaveLength(1)
        await expect(canvasElement.querySelector('.stamp--pile')).toHaveTextContent('×3')
    },
}

export const FewStamps = {
    args: { profile: few_stamps },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(headings(canvasElement)).toEqual(['Deployments', 'Fleet roles'])
        await expect(canvasElement.querySelector('.achievement-sheets')).toHaveClass('is-side-by-side')
    },
}

export const NewPilot = {
    args: { profile: new_pilot },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(headings(canvasElement)).toEqual([])
        await expect(canvasElement).toHaveTextContent('Fly in one fleet of the Second Providence War.')
        await expect(canvasElement.querySelector('a')).toHaveAttribute('href', '/fleets/')
    },
}

export const AnotherPilotWithNone = {
    args: { profile: new_pilot, own: false },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement).toHaveTextContent('No stamps yet')
        await expect(canvasElement).not.toHaveTextContent('Earn your first stamp')
    },
}

export const NotInOurCorporations = {
    args: { profile: new_pilot, can_fly: false },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(canvasElement.querySelector('a')).toHaveAttribute('href', '/alliance/corporations/')
    },
}
