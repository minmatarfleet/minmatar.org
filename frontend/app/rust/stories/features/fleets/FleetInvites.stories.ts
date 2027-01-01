import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetInvites from '@components/blocks/FleetInvites.astro'
import { open_invites } from '../../../fixtures/features/fleet_seats'

export default {
    title: 'Features/Fleets/FleetInvites',
    component: FleetInvites,
    parameters: {
        docs: { description: { component: 'A fleet\'s Invites tab: a card per ship the fleet needs, the pilots who could fill the open one (loaded when shown), and who is invited with their answers.' } },
    },
    argTypes: {
        data: { control: 'object', description: 'The fleet\'s invites and seats.' },
        can_manage: { control: 'boolean', description: 'Can add, change and delete seats.' },
        can_invite: { control: 'boolean', description: 'Can send invites.' },
    },
    args: {
        fleet_id: 4201,
        data: open_invites,
        can_manage: true,
        can_invite: true,
        sent: true,
    },
    // PageBar owns #page-bar-work.
    decorators: [(Story: () => string) => `<div id="page-bar-work"></div>${Story()}`],
}

type Play = { canvasElement: HTMLElement }

export const Invited = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        const card = canvasElement.querySelector<HTMLElement>('[data-seat-card="1"]')!
        await expect(card).toHaveTextContent('5 of 17')
        await waitFor(() => expect(card).toHaveTextContent('1 waiting'))
        const rows = () => Array.from(canvasElement.querySelectorAll<HTMLElement>('[data-invite]')).filter((row) => row.style.display !== 'none')
        await waitFor(() => expect(rows()).toHaveLength(4))
        await userEvent.type(canvasElement.querySelector<HTMLInputElement>('.invited-pilots input[type="search"]')!, 'hilda')
        await waitFor(() => expect(rows()).toHaveLength(1))
    },
}

/** Someone who isn't a Strategic FC gets no list of owners, only the cards and answers. */
export const WithoutOwners = {
    args: { data: { ...open_invites, can_see_owners: false }, sent: false },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(await canvas.findByText('Hilda Brutor')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: /^To invite/ })).toBeNull()
    },
}
