import { expect, within } from 'storybook/test'
import FleetShips from '@components/blocks/FleetShips.astro'
import { fleet_ships_composition, fleet_ships_supply } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetShips',
    component: FleetShips,
    parameters: {
        docs: {
            description: {
                component: 'The Ships tab of a fleet (`/fleets/upcoming/<id>/`): what the fleet expects, under the doctrine page\'s headings and in its order, with each fit\'s contracts and market stock at staging, who is bringing it, Copy and, for the FC, Refit. The columns are named once above the first ship; phones name them under each number. A fit\'s name opens it in the page\'s FittingView. Outlines and labels are the doctrine page\'s. The scenarios show a pilot\'s view, the FC\'s, a fleet that ended and a fleet without ships.',
            },
        },
    },
    argTypes: {
        composition: { control: 'object', description: 'The fleet\'s ships (`FleetCompositionEntry[]`), each with whether it is one for the viewer to bring.' },
        supply: { control: 'object', description: 'Contract and market stock at staging. Without any, those columns aren\'t named.' },
        can_manage: { control: 'boolean', description: 'The FC: Refit, removing ships and volunteers.' },
        show_volunteers: { control: 'boolean', description: 'Off on a finished fleet.' },
    },
    args: { fleet_id: 41, composition: fleet_ships_composition, volunteers: [], refits: [], pilots: [], supply: fleet_ships_supply, doctrine_name: 'Hurricanes' },
}

const headings = (canvasElement: HTMLElement) => within(canvasElement).queryAllByRole('heading', { level: 3 }).map(h => h.textContent)

export const Pilot = {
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

export const FleetCommander = {
    args: { can_manage: true },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('button', { name: 'Refit' })).toHaveLength(1)
        // Only the ship the FC added can be taken off.
        await expect(canvas.getAllByRole('button', { name: 'Remove ship' })).toHaveLength(1)
    },
}

export const Ended = {
    args: { readonly: true, show_volunteers: false, supply: { entries: [] } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText('Pilots')).toBeNull()
        await expect(canvas.queryByText('Contracts')).toBeNull()
        await expect(canvas.getAllByRole('button', { name: /^Copy fit/ })).toHaveLength(5)
    },
}

export const NoShips = {
    args: { composition: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryAllByRole('listitem')).toHaveLength(0)
    },
}
