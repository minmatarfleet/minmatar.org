import { expect, within } from 'storybook/test'
import FleetShips from '@components/blocks/FleetShips.astro'
import { fleet_ships_composition } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetShips',
    component: FleetShips,
    parameters: {
        docs: {
            description: {
                component: 'The ships a finished fleet asked for (`/fleets/history/<id>/`), under the doctrine page\'s headings and in its order, each with Copy. A fit\'s name opens it in the page\'s FittingView. A fleet that hasn\'t happened yet shows FleetBring instead. The scenarios show a finished fleet and one without ships.',
            },
        },
    },
    argTypes: {
        composition: { control: 'object', description: 'The fleet\'s ships (`FleetCompositionEntry[]`).' },
        doctrine_name: { control: 'text', description: 'The doctrine, named above the ships.' },
    },
    args: { composition: fleet_ships_composition, doctrine_name: 'Hurricanes' },
}

const headings = (canvasElement: HTMLElement) => within(canvasElement).queryAllByRole('heading', { level: 3 }).map(h => h.textContent)

export const Ended = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(headings(canvasElement)).toEqual(['Damage', 'Remote Repair', 'Dreads'])
        await expect(canvas.getAllByRole('listitem')).toHaveLength(5)
        await expect(canvas.getByRole('link', { name: 'Hurricane' }).getAttribute('href')).toContain('/ships/fittings/normal/1203')
        await expect(canvas.getAllByRole('button', { name: /^Copy fit/ })).toHaveLength(5)
        await expect(canvas.getByText('Minmatar Fleet Academy')).toBeVisible()
        await expect(canvas.getByText('Primary')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Refit' })).toBeNull()
    },
}

export const NoShips = {
    args: { composition: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryAllByRole('listitem')).toHaveLength(0)
    },
}
