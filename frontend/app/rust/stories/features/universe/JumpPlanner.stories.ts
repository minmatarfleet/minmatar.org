import { expect, userEvent, waitFor, within } from 'storybook/test'
import JumpPlanner from '@components/blocks/jump_planner/JumpPlanner.astro'
import * as fixtures from '../../../fixtures/features/jump_planner'

export default {
    title: 'Features/Universe/JumpPlanner',
    component: JumpPlanner,
    parameters: {
        docs: {
            description: {
                component: 'One capital ship\'s jumps: the ship, where to and when, up to three plans, the route on EVE\'s map, and each stop with its red timer, dock and losses. Every change asks for the whole block again. A stop opens into its stations, who kills there and the systems that could be it instead.',
            },
        },
    },
    argTypes: {
        page: { control: 'object', description: 'What was picked, the pilot\'s capitals and the route (JumpPage).' },
    },
    args: { page: fixtures.planned },
}

type Play = { canvasElement: HTMLElement }

export const Route = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: 'Straight through' })).toBeChecked()
        await expect(canvas.getByRole('radio', { name: 'Rest at both' })).not.toBeChecked()
        const stops = within(canvas.getByRole('region', { name: 'Stops' }))
        await expect(stops.getAllByRole('heading', { level: 3 }).map(stop => stop.textContent)).toEqual(['Oskeld', 'Brennir', 'Tovrin'])
        await expect(stops.getAllByText('29:16').length).toBeGreaterThan(0)
    },
}

export const StopOpened = {
    play: async ({ canvasElement }: Play) => {
        const stops = within(within(canvasElement).getByRole('region', { name: 'Stops' }))
        await userEvent.click(stops.getByRole('button', { name: 'Details of Oskeld' }))
        await waitFor(() => expect(stops.getByText('3 capitals')).toBeVisible())
        await expect(stops.getByText('Closed to us')).toBeVisible()
        await expect(stops.getByRole('button', { name: 'Use Vesker' })).toBeVisible()
        await expect(stops.getByRole('button', { name: /^See all 4/ })).toBeVisible()
    },
}

export const AlreadyOpen = {
    args: { page: fixtures.stop_open },
    play: async ({ canvasElement }: Play) => {
        await waitFor(() => expect(within(canvasElement).getByRole('button', { name: 'Use Ildur' })).toBeVisible())
    },
}

export const FatigueUnseen = {
    args: { page: fixtures.fatigue_unseen },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByLabelText('Fatigue now')).toHaveValue('')
        await expect(canvas.getByRole('link', { name: 'Read it from EVE' })).toHaveAttribute('href', expect.stringContaining('with=Desktop'))
    },
}

export const TooFar = {
    args: { page: fixtures.too_far },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toHaveTextContent('Tovrin')
        await expect(canvas.queryByRole('region', { name: 'Stops' })).toBeNull()
    },
}

export const CantUndock = {
    args: { page: fixtures.stuck },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: "You can't undock it in Oskeld" })).toBeVisible()
        await expect(canvas.queryByLabelText('Fatigue now')).toBeNull()
    },
}

export const NoKeepstar = {
    args: { page: fixtures.no_keepstar },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText(/Keepstar/)).toBeVisible()
    },
}

export const NoCapital = {
    args: { page: fixtures.no_capital },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'No capital yet? Try one on.' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /Revelation/ })).toHaveAttribute('href', expect.stringContaining('ship=19720'))
    },
}
