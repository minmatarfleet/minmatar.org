import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetWho from '@components/blocks/FleetWho.astro'
import { fleet_ships_managed, fleet_ships_view } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetWho',
    component: FleetWho,
    parameters: { docs: { description: { component: 'Who is coming, in the Participants tab: a row for each ship the FC asked for, with the pilots\' portraits and how many of how many. Everyone in another ship is behind See everyone, which also names each pilot. The scenarios show a pilot, the FC (who can take a pilot off) and a fleet nobody signed up for.' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
    },
    args: { view: fleet_ships_view },
}

export const Pilot = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '17 coming' })).toBeVisible()
        await expect(canvas.getByText(/3 more in other ships/)).toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'See everyone' }))
        await waitFor(() => expect(canvas.getByText('Pilot 21')).toBeVisible())
        await expect(canvas.queryByRole('button', { name: /Pilot 21/ })).toBeNull()
    },
}

export const FleetCommander = {
    args: { view: fleet_ships_managed },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'See everyone' }))
        await expect((await canvas.findByRole('button', { name: /Pilot 21/ })).getAttribute('hx-post')).toContain('action=take_off')
    },
}

export const Nobody = {
    args: { view: { ...fleet_ships_view, targets: [], volunteers: [], coming: { ...fleet_ships_view.coming, counts: {} } } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryAllByRole('listitem')).toHaveLength(0)
    },
}
