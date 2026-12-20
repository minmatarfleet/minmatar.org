import { expect, within } from 'storybook/test'
import BrsPilots from '@components/blocks/brs/BrsPilots.astro'
import { brs_two_sides } from '../../../fixtures/features/battle-reports'

export default {
    title: 'Features/Fleets/BrsPilots',
    component: BrsPilots,
    parameters: {
        docs: {
            description: {
                component: 'A battle report\'s teams side by side (`/brs/<slug>`, Involved and Damage), as br.evetools draws them: "Team A" and its name, ISK lost, efficiency, ships lost and damage dealt, the team\'s groups, then each pilot with the ship they flew (red when lost, linking to the killmail), their damage and kills. "+N" opens a pilot\'s other ships. With `move_url` (the creator) each group has « » to move it to the next team, saved at once.',
            },
        },
    },
    argTypes: {
        sides: { control: 'object', description: 'The teams, in order.' },
        sort: { control: 'select', options: ['involved', 'damage'], description: 'Involved lists groups then pilots; Damage sorts pilots by damage dealt.' },
        move_url: { control: 'text', description: 'The report partial, for the « » moves; null hides them.' },
    },
    args: { sides: brs_two_sides },
    decorators: [(Story: () => string) => `<div x-data="{ shown: [0, 1] }" style="width: 1200px; max-width: 100%">${Story()}</div>`],
}

export const Involved = {
    args: { sides: brs_two_sides },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Team A')).toBeVisible()
        await expect(canvas.getByText('Team B')).toBeVisible()
        await expect(canvas.getByText('65%')).toBeVisible()
        await expect(canvasElement.querySelectorAll('.brs-pilots__row--lost').length).toBe(2)
        await expect(canvasElement.querySelector('a[href="https://zkillboard.com/kill/131000003/"]')).not.toBeNull()
        await expect(canvasElement.querySelector('.brs-groups__move')).toBeNull()
    },
}

export const Damage = {
    args: { sides: brs_two_sides, sort: 'damage' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const names = [...canvasElement.querySelectorAll('.brs-pilots__name')].map(name => name.textContent)
        await expect(names.slice(0, 2)).toEqual(['Ivy dog', 'Grus Sun-Stealer'])
        await expect(canvasElement.querySelector('.brs-groups')).toBeNull()
    },
}

export const CreatorMovesGroups = {
    args: { sides: brs_two_sides, move_url: '/partials/brs_report_component?slug=k7Qd2m' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const next = canvas.getByRole('button', { name: 'Move Minmatar Fleet Alliance to team B' })
        await expect(next).toBeEnabled()
        await expect(next.getAttribute('hx-vals')).toBe(JSON.stringify({ group: 99011978, side: 1 }))
        await expect(canvasElement.querySelectorAll('.brs-groups__move:disabled').length).toBe(2)
    },
}
