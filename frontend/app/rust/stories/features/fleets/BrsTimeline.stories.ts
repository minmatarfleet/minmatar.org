import { expect, within } from 'storybook/test'
import BrsTimeline from '@components/blocks/brs/BrsTimeline.astro'
import { brs_timeline_one_system, brs_timeline_two_systems } from '../../../fixtures/features/battle-reports'

export default {
    title: 'Features/Fleets/BrsTimeline',
    component: BrsTimeline,
    parameters: {
        docs: {
            description: {
                component: 'A battle report\'s killmails in order (`/brs/<slug>`, Timeline): EVE time, hull, victim linking to the killmail on zKillboard, ISK, and a stripe in the colour of the side that lost it. With more than one system each row names its system.',
            },
        },
    },
    argTypes: {
        report: { control: 'object', description: 'The report\'s killmails and systems.' },
    },
    args: { report: brs_timeline_one_system },
    decorators: [(Story: () => string) => `<div style="width: 760px; max-width: 100%">${Story()}</div>`],
}

export const OneSystem = {
    args: { report: brs_timeline_one_system },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelectorAll('.brs-timeline__row').length).toBe(3)
        await expect(canvas.getByText('17:17')).toBeVisible()
        await expect(canvasElement.querySelector('a[href="https://zkillboard.com/kill/131000003/"]')).not.toBeNull()
        await expect(canvas.queryByText(/· Dal/)).toBeNull()
    },
}

export const TwoSystems = {
    args: { report: brs_timeline_two_systems },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/Scorpion · Lantorn/)).toBeVisible()
        await expect(canvas.getByText(/Typhoon · Dal/)).toBeVisible()
    },
}
