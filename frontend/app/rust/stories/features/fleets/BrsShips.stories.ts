import { expect, userEvent, waitFor, within } from 'storybook/test'
import BrsShips from '@components/blocks/brs/BrsShips.astro'
import { brs_killmails, brs_two_sides } from '../../../fixtures/features/battle-reports'

const CLASSES: Record<number, string> = { 644: 'Battleship', 642: 'Battleship', 24692: 'Battleship', 19720: 'Dreadnought', 670: 'Capsule' }

// Rows in the order the list shows them: its sort's CSS `order` value.
const names = (list: Element, sort: 'isk' | 'flown' = 'isk') => [...list.querySelectorAll<HTMLElement>('.brs-ships__row')]
    .sort((a, b) => Number(a.style.getPropertyValue(`--${sort}-order`)) - Number(b.style.getPropertyValue(`--${sort}-order`)))
    .map(row => row.querySelector('strong')?.textContent)

export default {
    title: 'Features/Fleets/BrsShips',
    component: BrsShips,
    parameters: {
        docs: {
            description: {
                component: 'A battle report\'s Summary (`/brs/<slug>`), as br.evetools lists it: under each team\'s block, one row per ship type with its class under the name, how many flew, how many died (red) and the ISK they cost, with a bar against the team\'s costliest type. Each team\'s chips switch its own list between types and classes, and between sorting by ISK lost and by how many flew.',
            },
        },
    },
    argTypes: {
        sides: { control: 'object', description: 'The teams, in order.' },
        killmails: { control: 'object', description: 'The report\'s killmails, for the ISK each type cost.' },
        ship_classes: { control: 'object', description: 'Each type\'s ship class by type id; a type without one is "Other ships", and fighters are left out.' },
    },
    args: { sides: brs_two_sides, killmails: brs_killmails, ship_classes: CLASSES },
    decorators: [(Story: () => string) => `<div x-data="{ shown: [0, 1] }" style="width: 1200px; max-width: 100%">${Story()}</div>`],
}

export const Types = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const team_b = canvasElement.querySelectorAll('.brs-ships[data-view="types"]')[1]
        await expect(names(team_b)).toEqual(['Revelation', 'Apocalypse', 'Abaddon'])
        await expect(canvas.getAllByText('Dreadnought')[0]).toBeVisible()
        await expect(team_b.querySelector('.brs-ships__isk')?.textContent?.trim()).toBe('2.4B\u00a0ISK')
    },
}

export const Classes = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getAllByRole('button', { name: 'Classes' })[1])
        const team_b = canvasElement.querySelectorAll('.brs-ships[data-view="classes"]')[1]
        await waitFor(() => expect(team_b).toBeVisible())
        await expect(names(team_b)).toEqual(['Dreadnought', 'Battleship'])
        await waitFor(() => expect(canvasElement.querySelectorAll('.brs-ships[data-view="types"]')[1]).not.toBeVisible())
        // Team A's list is its own: it still shows types.
        await expect(canvasElement.querySelectorAll('.brs-ships[data-view="types"]')[0]).toBeVisible()
    },
}

export const SortedByFlown = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const team_a = canvasElement.querySelectorAll('.brs-ships[data-view="types"]')[0]
        await userEvent.click(canvas.getAllByRole('button', { name: 'Flown' })[0])
        // The class binding applies in a browser; here the state is checked.
        await waitFor(() => expect((window as any).Alpine.$data(team_a).ships_sort).toBe('flown'))
        const team_b = canvasElement.querySelectorAll('.brs-ships[data-view="types"]')[1]
        await expect((window as any).Alpine.$data(team_b).ships_sort).toBe('isk')
        // Every type flew once, so ISK breaks the tie.
        await expect(names(team_b, 'flown')).toEqual(['Revelation', 'Apocalypse', 'Abaddon'])
    },
}
