import { expect, within } from 'storybook/test'
import FleetMasthead from '@components/blocks/FleetMasthead.astro'
import { fleet_ships_view } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetMasthead',
    component: FleetMasthead,
    parameters: { docs: { description: { component: 'When, where and who, at the top of a fleet page (`/fleets/upcoming/<id>`). The outline and its label say what kind of fleet it is: strategic red, non strategic orange, training white, NPSI purple. A fleet whose doctrine has a Navy variant says which it flies. The scenarios show each type, a cancelled fleet and a Navy one.' } } },
    argTypes: {
        fleet: { control: 'object', description: 'The fleet.' },
        staging_id: { control: 'number', description: 'The staging system, for the pilot\'s distance to it. Without one the link only sets the destination.' },
    },
    args: { fleet: fleet_ships_view.fleet },
}

export const Strategic = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Strategic fleet')).toBeVisible()
        await expect(canvas.getByText("Kel'dar Atram")).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Set destination' })).toBeVisible()
    },
}

export const NonStrategic = {
    args: { fleet: { ...fleet_ships_view.fleet, type: 'non_strategic' } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Non strategic fleet')).toBeVisible()
    },
}

export const Training = {
    args: { fleet: { ...fleet_ships_view.fleet, type: 'training' } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Training fleet')).toBeVisible()
    },
}

export const Npsi = {
    args: { fleet: { ...fleet_ships_view.fleet, type: 'npsi' } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('NPSI fleet')).toBeVisible()
    },
}

export const Cancelled = {
    args: { fleet: { ...fleet_ships_view.fleet, status: 'cancelled' } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('button', { name: 'Set destination' })).toBeNull()
    },
}

export const WithVariant = {
    args: { fleet: { ...fleet_ships_view.fleet, doctrine_variant: 'navy' } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Navy')).toBeVisible()
        await expect(canvas.getByText('Tech 1 and navy only')).toBeVisible()
    },
}
