import { expect, userEvent, waitFor, within } from 'storybook/test'
import JumpPlanner from '@components/blocks/jump_planner/JumpPlanner.astro'
import * as fixtures from '../../../fixtures/features/jump_planner'

export default {
    title: 'Features/Universe/JumpPlanner',
    component: JumpPlanner,
    parameters: {
        docs: {
            description: {
                component: 'One capital ship\'s jumps: the ship, where to and when, up to three plans, the route on EVE\'s map, and each stop with its red timer, dock and losses. Every change asks for the whole block again. A stop\'s name lists the systems that could be it instead; the row opens into its stations and who kills there.',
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
        await expect(stops.getAllByRole('heading', { level: 3 }).map(stop => stop.textContent?.trim())).toEqual(['Oskeld', 'Brennir', 'Tovrin'])
        await expect(stops.getAllByText('29:16').length).toBeGreaterThan(0)
    },
}

export const StopOpened = {
    play: async ({ canvasElement }: Play) => {
        const stops = within(within(canvasElement).getByRole('region', { name: 'Stops' }))
        await userEvent.click(stops.getByRole('button', { name: 'Details of Oskeld' }))
        await waitFor(() => expect(stops.getByText('3 capitals')).toBeVisible())
        await expect(stops.getByText('Closed to us')).toBeVisible()
    },
}

export const ChangeStop = {
    play: async ({ canvasElement }: Play) => {
        const stops = within(within(canvasElement).getByRole('region', { name: 'Stops' }))
        // The destination isn't a stop to change.
        await expect(stops.queryByRole('button', { name: 'Change Tovrin' })).toBeNull()
        await userEvent.click(stops.getByRole('button', { name: 'Change Oskeld' }))
        const page = within(document.body)
        await waitFor(() => expect(page.getByRole('button', { name: /^Vesker/ })).toBeVisible())
    },
}

export const AlreadyOpen = {
    args: { page: fixtures.stop_open },
    play: async ({ canvasElement }: Play) => {
        await waitFor(() => expect(within(canvasElement).getByRole('button', { name: 'Details of Brennir' })).toHaveAttribute('aria-expanded', 'true'))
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
        await expect(canvas.getByRole('button', { name: 'Tell me when it can undock' })).toBeVisible()
    },
}

export const NoKeepstar = {
    args: { page: fixtures.no_keepstar },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText(/Keepstar/)).toBeVisible()
    },
}

export const AskForCynos = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Ask for cynos' }))
        const dialog = within(document.body)
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Send' })).toBeVisible())
        await expect(dialog.getAllByRole('checkbox', { checked: true })).toHaveLength(3)
        await expect(dialog.getByText('12 pilots')).toBeVisible()
        for (const system of dialog.getAllByRole('checkbox')) await userEvent.click(system)
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Send' })).toBeDisabled())
    },
}

export const Asked = {
    args: { page: fixtures.asked_for },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Take back the ask' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Ask for cynos' })).toBeNull()
        const stops = within(canvas.getByRole('region', { name: 'Stops' }))
        await expect(stops.getAllByText('Mara Kesh').length).toBeGreaterThan(0)
        await expect(stops.getAllByText('Asked 2').length).toBeGreaterThan(0)
        await expect(stops.getAllByText('All said no').length).toBeGreaterThan(0)
    },
}

export const AskedForAnotherRoute = {
    args: { page: fixtures.other_ask },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Haldis')).toBeVisible()
        await expect(canvas.getByText('Mara Kesh')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Take back the ask' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Ask for cynos' })).toBeVisible()
    },
}

export const NobodyToAsk = {
    args: { page: fixtures.nobody_to_ask },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Nobody to ask for a cyno on this route.')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Ask for cynos' })).toBeNull()
    },
}

export const CantAsk = {
    args: { page: fixtures.cannot_ask },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('button', { name: 'Ask for cynos' })).toBeNull()
    },
}

export const AskFailed = {
    args: { page: fixtures.ask_failed },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('That time has passed')
    },
}

export const WaitingToUndock = {
    args: { page: fixtures.watching },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText("You'll get a Discord message when it can undock.")).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Tell me when it can undock' })).toBeNull()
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
