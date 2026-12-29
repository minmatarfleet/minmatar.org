import { expect, userEvent, waitFor, within } from 'storybook/test'
import AssociateJoin from '@components/blocks/associates/AssociateJoin.astro'
import { boreal, owned_structures, quiet_harbour, ready_checks, waiting_request } from '../../../fixtures/features/associates'

export default {
    title: 'Features/Corporations and tribes/AssociateJoin',
    component: AssociateJoin,
    parameters: {
        docs: {
            description: {
                component: 'The CEO\'s screens of `/alliance/corporations/associates/bring/`: sign in, pick a corporation, the two things to do in EVE, what is in the way, the help ticket, one thing to fix, and when it joins. On phones the main action is pinned to the bottom.',
            },
        },
    },
    argTypes: {
        screen: { control: 'object', description: 'What to show (JoinScreen in helpers/associates).' },
        error: { control: 'text', description: 'Why the last press did not work.' },
    },
    args: { screen: { view: 'checks', checks: ready_checks } },
}

type Play = { canvasElement: HTMLElement }

export const TwoThings = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Two things to do in EVE' })).toBeVisible()
        await expect(canvas.getByText('As Arda Vell, CEO of Boreal Foundry.')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'I’ve done both' })).toBeVisible()
    },
}

export const StructuresNotChecked = {
    args: { screen: { view: 'checks', checks: { ...ready_checks, structures_checked: false } } },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Three things to do in EVE' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Let the site check' })).toBeVisible()
    },
}

export const SignIn = {
    args: { screen: { view: 'sign_in' } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Log in with EVE as the CEO' })).toBeVisible()
    },
}

export const WhichCorporation = {
    args: { screen: { view: 'which', corporations: [boreal, quiet_harbour] } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getAllByRole('listitem').length).toBe(2)
    },
}

export const OwnsStructures = {
    args: { screen: { view: 'checks', checks: { ...ready_checks, ready: false, structures: owned_structures } } },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Boreal Foundry still owns 6 structures' })).toBeVisible()
        await expect(canvas.getByText('Osoggur VI')).not.toBeVisible()
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 6' }))
        await waitFor(() => expect(canvas.getByText('Osoggur VI')).toBeVisible())
    },
}

export const InAnotherAlliance = {
    args: { screen: { view: 'checks', checks: { ...ready_checks, ready: false, alliance_id: 99005338, alliance_name: 'Cobalt Concord' } } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Boreal Foundry is in Cobalt Concord. Quit it in EVE.')).toBeVisible()
    },
}

export const TicketOpen = {
    args: { screen: { view: 'request', request: waiting_request, tries: 0 } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('link', { name: /Open the ticket/ })).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Withdraw' })).toBeVisible()
    },
}

export const TicketSlow = {
    args: { screen: { view: 'request', request: { ...waiting_request, ticket_url: '' }, tries: 10 } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText(/Discord is slow/)).toBeVisible()
    },
}

export const OneThingToFix = {
    args: { screen: { view: 'request', request: { ...waiting_request, status: 'fixing', fix_reason: 'no_application' }, tries: 0 } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('We can’t see an application from Boreal Foundry in EVE.')).toBeVisible()
        await expect(within(canvasElement).getByRole('heading', { name: 'Apply to Associates' })).toBeVisible()
    },
}

export const Accepted = {
    args: { screen: { view: 'request', request: { ...waiting_request, status: 'accepted', joins_at: '2125-12-24T18:40:00Z' }, tries: 0 } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('heading', { name: /^You join .* at 18:40$/ })).toBeVisible()
    },
}
