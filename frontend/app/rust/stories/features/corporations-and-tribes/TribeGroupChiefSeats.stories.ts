import { expect, within } from 'storybook/test'
import TribeGroupChiefSeats from '@components/blocks/TribeGroupChiefSeats.astro'
import { tribe_group_chief_seats } from '../../../fixtures/features/corporations-and-tribes'
import { EVE } from '../../_controls'

const PARTIAL = '/partials/tribe_group_chief_seats_component/?tribe_id=3&group_id=7'
const seats = tribe_group_chief_seats.chiefs

export default {
    title: 'Features/Corporations and tribes/TribeGroupChiefSeats',
    component: TribeGroupChiefSeats,
    parameters: {
        docs: {
            description: {
                component: 'The Members tab\'s Chiefs section: a card per timezone seat (USTZ, EUTZ, AUTZ). A filled seat shows its chief. Open seats show only to the group\'s members and to whoever seats chiefs, with a + when the viewer can act: members of 30 days or more **Volunteer**, the tribe chief and structure managers **Appoint** any member. A newer member sees when they can volunteer; a volunteer sees their waiting offer and can **Withdraw** it. Volunteering and withdrawing post to `tribe_group_chief_seats_component`, which renders the section again with a status line.',
            },
        },
    },
    argTypes: {
        group: { control: 'object', description: 'GET /api/tribes/{tribe_id}/groups/{id}, with the viewer\'s chief flags.' },
        partial_url: { control: 'text' },
        status: { control: 'object', description: 'The line after an action; null for none.' },
    },
    args: {
        group: tribe_group_chief_seats,
        partial_url: PARTIAL,
        status: null,
    },
}

export const Member = {
    name: 'A member of 30 days',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Chiefs' })).toBeVisible()
        await expect(canvas.getAllByRole('article')).toHaveLength(3)
        await expect(canvas.getByText(EVE.character_name)).toBeVisible()
        await expect(canvas.getAllByRole('button', { name: 'Volunteer' })).toHaveLength(2)
    },
}

export const NewMember = {
    name: 'A member short of 30 days',
    args: { group: { ...tribe_group_chief_seats, can_volunteer_chief: false, chief_volunteer_from: '2027-01-09T10:00:00+00:00' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText(/You can volunteer from/)).toHaveLength(2)
        for (const button of canvas.getAllByRole('button', { name: 'Volunteer' }))
            await expect(button).toBeDisabled()
    },
}

export const Waiting = {
    name: 'An offer waiting',
    args: {
        group: {
            ...tribe_group_chief_seats,
            can_volunteer_chief: false,
            chief_offer_id: 5,
            chiefs: [seats[0], { ...seats[1], has_volunteered: true }, seats[2]],
        },
        status: { text: 'Offer sent. The alliance executor answers by Discord DM.', ok: true },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('status')).toHaveTextContent('Offer sent.')
        await expect(canvas.getByText('Your offer is waiting')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Withdraw' })).toHaveAttribute('hx-post', `${PARTIAL}&action=withdraw&offer_id=5`)
    },
}

export const TribeChief = {
    name: 'The tribe chief',
    args: {
        group: {
            ...tribe_group_chief_seats,
            is_member: false,
            can_volunteer_chief: false,
            can_seat_chief: true,
            chiefs: [seats[0], { ...seats[1], offer_count: 1 }, seats[2]],
        },
    },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('button', { name: /^Appoint the/ })).toHaveLength(2)
        await expect(canvas.getByRole('button', { name: 'Change the USTZ chief' })).toBeVisible()
        await expect(canvas.getByText('1 offer waiting')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Volunteer' })).toBeNull()
    },
}

export const Outsider = {
    name: 'Not a member',
    args: { group: { ...tribe_group_chief_seats, is_member: false, can_volunteer_chief: false } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('article')).toHaveLength(1)
        await expect(canvas.queryByText('Open seat')).toBeNull()
    },
}
