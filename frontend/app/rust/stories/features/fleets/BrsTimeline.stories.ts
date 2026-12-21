import { expect, within } from 'storybook/test'
import BrsTimeline from '@components/blocks/brs/BrsTimeline.astro'
import { brs_killmails, brs_two_sides } from '../../../fixtures/features/battle-reports'

export default {
    title: 'Features/Fleets/BrsTimeline',
    component: BrsTimeline,
    parameters: {
        docs: {
            description: {
                component: 'A battle report\'s losses (`/brs/<slug>`, Timeline), as br.evetools lists them: under each team\'s block, the ships it lost in the order they died, with hull, victim and ship linking to the killmail on zKillboard, system and EVE time, and the ISK lost.',
            },
        },
    },
    argTypes: {
        sides: { control: 'object', description: 'The teams, in order.' },
        killmails: { control: 'object', description: 'The report\'s killmails, in any order.' },
    },
    args: { sides: brs_two_sides, killmails: brs_killmails },
    decorators: [(Story: () => string) => `<div x-data="{ shown: [0, 1] }" style="width: 1200px; max-width: 100%">${Story()}</div>`],
}

export const Losses = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const [team_a, team_b] = [...canvasElement.querySelectorAll('.brs-timeline')]
        await expect(team_a.querySelectorAll('.brs-timeline__victim').length).toBe(1)
        const victims = [...team_b.querySelectorAll('.brs-timeline__victim strong')].map(name => name.textContent)
        await expect(victims).toEqual(['Fallen Aurora', 'Kara Corvinus'])
        await expect(canvas.getByText('17:22')).toBeVisible()
        await expect(canvas.getByText(/Lantorn/)).toBeVisible()
        await expect(canvasElement.querySelector('a[href="https://zkillboard.com/kill/131000003/"]')).not.toBeNull()
    },
}

export const TeamWithoutLosses = {
    args: { killmails: brs_killmails.filter(mail => mail.team === 1) },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No losses')).toBeVisible()
        await expect(canvasElement.querySelectorAll('.brs-timeline').length).toBe(1)
    },
}
