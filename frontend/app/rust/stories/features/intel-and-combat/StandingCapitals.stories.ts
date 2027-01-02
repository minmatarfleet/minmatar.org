import { expect, userEvent, waitFor, within } from 'storybook/test'
import StandingCapitals from '@components/blocks/affiliations/StandingCapitals.astro'
import * as fixtures from '../../../fixtures/features/capitals'

export default {
    title: 'Features/Intel and combat/StandingCapitals',
    component: StandingCapitals,
    parameters: {
        docs: {
            description: {
                component: 'The Capitals tab of a group\'s page (`StandingGroup`), for Fleet Commanders and Recon: how many pilots fly which capitals, what scouts counted for a fleet, and the pilots. Loaded and redrawn by `/partials/affiliation_capitals_component/`.',
            },
        },
    },
    argTypes: {
        capitals: { control: 'object', description: 'The pilots and the counts (CapitalPilotList), or null for a group nobody tracks.' },
        url: { control: 'text', description: 'Partial that takes Track and Stop tracking.' },
        refusal: { control: 'text', description: 'Why the last change didn\'t save.' },
    },
    args: { capitals: fixtures.tracked, url: '/partials/affiliation_capitals_component/?alliance_id=110' },
}

type Play = { canvasElement: HTMLElement }

export const Tracked = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('active capital pilots')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Hold the Fortizar' })).toBeVisible()
        await expect(canvas.getByText('Zane Orrin')).not.toBeVisible()
        await userEvent.click(await canvas.findByRole('button', { name: 'Show all 18' }))
        await waitFor(() => expect(canvas.getByText('Zane Orrin')).toBeVisible())
        await expect(canvas.getByRole('button', { name: 'Export CSV' })).toBeVisible()
    },
}

export const Untracked = {
    args: { capitals: null },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Track their capitals' })).toBeVisible()
        await expect(canvas.queryByRole('table')).toBeNull()
    },
}

export const StillLoading = {
    args: { capitals: fixtures.still_loading },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Still loading: counts are partial')).toBeVisible()
        await expect(canvas.queryByText('Scouted for a fleet')).toBeNull()
        await expect(canvas.queryByRole('button', { name: /^Show all/ })).toBeNull()
    },
}
