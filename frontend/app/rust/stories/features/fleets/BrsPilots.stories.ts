import { expect, within } from 'storybook/test'
import BrsPilots from '@components/blocks/brs/BrsPilots.astro'
import { brs_killmails, brs_many_groups, brs_two_sides } from '../../../fixtures/features/battle-reports'

export default {
    title: 'Features/Fleets/BrsPilots',
    component: BrsPilots,
    parameters: {
        docs: {
            description: {
                component: 'A battle report\'s teams side by side (`/brs/<slug>`, Involved and Damage), as br.evetools draws them. Each team starts with the block every tab shares (BrsSideColumn): "Team A (290)" and its name, ISK lost, efficiency, ships lost and damage, then its groups, which scroll after five and a half rows. Then each pilot under column headings, in the fleet report\'s own row (FleetBattlePilotRow); a pilot who reshipped shows every hull in the order flown, joined by arrows, named on hover. With `move_url` (the creator) each group has « » to move it to the next team, saved at once.',
            },
        },
    },
    argTypes: {
        sides: { control: 'object', description: 'The teams, in order.' },
        killmails: { control: 'object', description: 'The report\'s killmails, for the ISK each pilot lost.' },
        sort: { control: 'select', options: ['involved', 'damage'], description: 'Involved keeps the report\'s order; Damage sorts pilots by damage dealt.' },
        move_url: { control: 'text', description: 'The report partial, for the « » moves; null hides them.' },
    },
    args: { sides: brs_two_sides, killmails: brs_killmails },
    decorators: [(Story: () => string) => `<div x-data="{ shown: [0, 1] }" style="width: 1200px; max-width: 100%">${Story()}</div>`],
}

export const Involved = {
    args: { sides: brs_two_sides, killmails: brs_killmails },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Team A (290)' })).toBeVisible()
        await expect(canvas.getByRole('heading', { name: 'Team B (169)' })).toBeVisible()
        await expect(canvas.getByText('65%')).toBeVisible()
        await expect(canvasElement.querySelectorAll('.brs-pilots__head').length).toBe(2)
        await expect(canvasElement.querySelectorAll('.br-pilot--lost').length).toBe(3)
        await expect(canvasElement.querySelector('a[href="https://zkillboard.com/kill/131000003/"]')).not.toBeNull()
        await expect(canvasElement.querySelector('.brs-groups__move')).toBeNull()
    },
}

export const Reshipped = {
    args: { sides: brs_two_sides, killmails: brs_killmails },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const row = [...canvasElement.querySelectorAll('.br-pilot')].find(pilot => pilot.textContent?.includes('Fallen Aurora')) as HTMLElement
        const hulls = row.querySelectorAll('.br-pilot__hull')
        await expect(hulls.length).toBe(2)
        await expect(hulls[0].getAttribute('href')).toBe('https://zkillboard.com/kill/131000002/')
        await expect(hulls[1].getAttribute('data-tippy-content')).toBe('Abaddon')
        await expect(row.querySelectorAll('.br-pilot__arrow').length).toBe(1)
    },
}

export const Damage = {
    args: { sides: brs_two_sides, killmails: brs_killmails, sort: 'damage' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const names = [...canvasElement.querySelectorAll('.br-pilot__name')].map(name => name.textContent)
        await expect(names.slice(0, 2)).toEqual(['Ivy dog', 'Grus Sun-Stealer'])
        await expect(canvasElement.querySelectorAll('.brs-groups').length).toBe(2)
    },
}

export const ManyGroupsScroll = {
    tags: ['browser'],
    args: { sides: brs_many_groups, killmails: brs_killmails },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const [few, many] = [...canvasElement.querySelectorAll<HTMLElement>('.brs-groups')]
        await expect(many.scrollHeight).toBeGreaterThan(many.clientHeight)
        await expect(many.getAttribute('tabindex')).toBe('0')
        await expect(few.scrollHeight).toBe(few.clientHeight)
        const [head_a, head_b] = [...canvasElement.querySelectorAll<HTMLElement>('.brs-pilots__head')]
        await expect(Math.round(head_a.getBoundingClientRect().top)).toBe(Math.round(head_b.getBoundingClientRect().top))
    },
}

export const CreatorMovesGroups = {
    args: { sides: brs_two_sides, killmails: brs_killmails, move_url: '/partials/brs_report_component?slug=k7Qd2m' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const next = canvas.getByRole('button', { name: 'Move Minmatar Fleet Alliance to team B' })
        await expect(next).toBeEnabled()
        await expect(next.getAttribute('hx-vals')).toBe(JSON.stringify({ group: 99011978, side: 1 }))
        await expect(canvasElement.querySelectorAll('.brs-groups__move:disabled').length).toBe(2)
    },
}
