import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingHistory from '@components/blocks/FittingHistory.astro'
import type { PlayArgs } from './_helpers'
import { fit_history } from '../../../fixtures/features/ships'
import { eve_day_short } from '@helpers/date'

export default {
    title: 'Features/Ships/FittingHistory',
    component: FittingHistory,
    parameters: { docs: { description: { component: 'What changed in a fit, when and who changed it: a row per person and day, the details behind a click. Public. From `GET /api/fittings/{id}/changes`.' } } },
    argTypes: {
        history: { control: 'object', description: 'The changes (`FittingChanges`), newest first.' },
    },
    args: { history: fit_history },
}

export const Closed = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('Weapon Disruptor, Warp Scrambler +1')).toBeVisible()
        await expect(view.getByText('Senna Vakir')).toBeVisible()
        await expect(view.getByText('3 refits')).toBeVisible()
        await expect(view.getByText(`Changes before ${eve_day_short('en', '2026-04-05')} weren’t kept.`)).toBeVisible()
        await expect(view.getByText('DDO Scoped Tracking Disruptor I')).not.toBeVisible()
    },
}

export const Opened = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        for (const row of canvasElement.querySelectorAll<HTMLElement>('.fitting-history__change > summary')) await userEvent.click(row)
        await waitFor(() => expect(view.getByText('DDO Scoped Tracking Disruptor I')).toBeVisible())
        await expect(view.getByText('Omni')).toBeVisible()
        await expect(view.getByText('Nanite Repair Paste')).not.toBeVisible()
        await userEvent.click(canvasElement.querySelector<HTMLElement>('.fitting-history__cargo > summary') as HTMLElement)
        await waitFor(() => expect(view.getByText('Nanite Repair Paste')).toBeVisible())
    },
}

export const NotOlderThanTheHistory = {
    name: 'Fit made after the history began',
    args: { history: { ...fit_history, kept_since: null } },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByText(/weren’t kept/)).toBeNull()
    },
}
