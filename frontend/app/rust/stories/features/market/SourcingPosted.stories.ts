import { expect, userEvent, waitFor, within } from 'storybook/test'
import SourcingPosted from '@components/blocks/sourcing/SourcingPosted.astro'
import { posted } from '../../../fixtures/features/sourcing'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/SourcingPosted',
    component: SourcingPosted,
    parameters: {
        docs: { description: { component: 'Fitting orders › Sourcing: what is posted, who claimed it and what arrived.' } },
    },
    argTypes: { rows: { control: 'object', description: '`SourcingPosted[]`.' } },
    args: { rows: posted },
}

export const Posted = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(eve_day_short('en', '2027-01-06'))).toBeVisible()
        await userEvent.click(canvas.getByText('Centum A-Type Kinetic Energized Membrane'))
        await waitFor(() => expect(canvas.getByText('Delivered 10')).toBeVisible())
        await expect(canvas.getByText(`Due ${eve_day_short('en', '2027-01-06')}`)).toBeVisible()
        await expect(canvas.getByText(`Buy order up by ${eve_day_short('en', '2026-12-27')}`)).toBeVisible()
    },
}

export const SeveralDates = {
    args: { rows: [posted[0], { ...posted[1], due_at: '2027-01-02T10:00:00Z' }] },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/Next due/)).toBeVisible()
        await expect(canvas.getByText(eve_day_short('en', '2027-01-02'))).toBeVisible()
    },
}

export const NobodyYet = {
    args: { rows: [posted[1]] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getAllByText('Nobody yet')[0]).toBeInTheDocument()
    },
}
