import { expect, userEvent, waitFor, within } from 'storybook/test'
import StandingList from '@components/blocks/affiliations/StandingList.astro'
import * as fixtures from '../../../fixtures/features/affiliations'

export default {
    title: 'Features/Intel and combat/StandingList',
    component: StandingList,
    parameters: {
        docs: {
            description: {
                component: 'Every group we have a standing with, on `/universe/affiliations/`, by standing, then the ones we only saved something about. Twenty groups show in each part until "Show all" is pressed. On the first day a Fleet Commander can start from the sides of the running campaign.',
            },
        },
    },
    argTypes: {
        standings: { control: 'object', description: 'The groups this pilot may see (IntelStandings).' },
        url: { control: 'text', description: 'Partial that adds a campaign\'s groups.' },
        error: { control: 'text', description: 'Why the last button did nothing.' },
    },
    args: { standings: fixtures.standings, url: '/partials/affiliation_list_component/' },
}

type Play = { canvasElement: HTMLElement }

export const EveryStanding = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Harbor Lights Don.t shoot anything/ })).toHaveAttribute('href', '/universe/affiliations/alliance/101/')
        await expect(canvas.getByRole('region', { name: 'No standing yet' })).toHaveTextContent('Paper Kite')
        await expect(canvas.getByText('Stages in Huola and Lamaa')).toBeVisible()
        await waitFor(() => expect(canvas.getByText('Grey Mile')).not.toBeVisible())
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 21' }))
        await waitFor(() => expect(canvas.getByText('Grey Mile')).toBeVisible())
    },
}

export const WithACoalition = {
    args: { standings: fixtures.standings_with_a_coalition },
    play: async ({ canvasElement }: Play) => {
        const tile = within(canvasElement).getByRole('link', { name: /The Birch League/ })
        await expect(tile).toHaveAttribute('href', '/universe/affiliations/coalition/9/')
        await expect(tile).toHaveTextContent(/\+4.*9 alliances.*Stay out of fights in Duskreach and Highfell/s)
    },
}

export const FirstDay = {
    args: { standings: fixtures.first_day },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Start from Example Campaign' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Add these 2 groups' })).toBeVisible()
    },
}

export const NothingYet = {
    args: { standings: fixtures.nobody_yet },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No groups yet')).toBeVisible()
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}
