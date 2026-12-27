import { expect, userEvent, within } from 'storybook/test'
import MentorClassRow from '@components/blocks/mentors/MentorClassRow.astro'
import { mentor_request } from '../../../fixtures/features/mentors'

export default {
    title: 'Features/Content/MentorClassRow',
    component: MentorClassRow,
    parameters: {
        docs: {
            description: {
                component: 'One row of "Your classes" on the Mentors page: a request or a class, seen by the mentor (leads with the pilot) or the pilot (leads with the class). It opens on what was said and the buttons, which go in the default slot. Rows with the same `group` open one at a time.',
            },
        },
    },
    argTypes: {
        side: { control: 'inline-radio', options: ['pilot', 'mentor'] },
        state: { control: 'inline-radio', options: ['asking', 'feedback', 'booked', 'waiting'], description: 'Leave out for a past class, which shows how it ended.' },
        open: { control: 'boolean' },
    },
}

export const AskingYou = {
    args: { request: mentor_request({ note: 'I still get lost on the overview.' }), side: 'mentor', state: 'asking', open: true },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Eskil Brandt')).toBeInTheDocument()
        await expect(canvas.getByText('Plays USTZ')).toBeInTheDocument()
    },
}

export const Booked = {
    args: { request: mentor_request({ status: 'booked', starts_at: '2026-12-29T01:00:00Z' }), side: 'pilot', state: 'booked' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const row = canvasElement.querySelector('details')!
        await expect(canvas.getByText('with Torvald Ironside')).toBeInTheDocument()
        await expect(row.open).toBe(false)
        await userEvent.click(canvas.getByText('Fleet basics'))
        await expect(row.open).toBe(true)
    },
}

export const PastClass = {
    args: { request: mentor_request({ status: 'done', starts_at: '2026-12-10T01:00:00Z' }), side: 'pilot' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByText('Done')).toBeInTheDocument()
        await expect(canvasElement.querySelector('details')).toBeNull()
    },
}
