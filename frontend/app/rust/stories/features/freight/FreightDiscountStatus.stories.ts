import { expect, within } from 'storybook/test'
import FreightDiscountStatus from '@components/blocks/freight/FreightDiscountStatus.astro'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

const applied = { code: 'WINTER20', error: '', percent: 20, amount: 32_000_000, last_day: '2026-12-31' }
const refused = (error: string, last_day: string | null = null) => ({ code: 'WINTER20', error, percent: 0, amount: 0, last_day })

export default {
    title: 'Features/Freight/FreightDiscountStatus',
    component: FreightDiscountStatus,
    parameters: {
        docs: {
            description: {
                component: 'Under the discount code box in step 4 of the freight checkout (`/market/freight/calculator/`): what the typed code does to this haul, or why it takes nothing off.',
            },
        },
    },
    argTypes: {
        discount: { control: 'object', description: '`FreightQuoteDiscount` from the quote, or null.' },
        pending: { control: 'boolean', description: 'A code is typed but nothing is priced yet.' },
        oob: { control: 'boolean', description: 'Swap out of band (the quote partial).' },
    },
    args: { discount: applied },
}

export const Applied = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(`20% off the total. Valid until ${eve_day_short('en', '2026-12-31')}.`)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Remove code' })).toBeVisible()
    },
}

export const Expired = {
    args: { discount: refused('expired', '2026-11-30') },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText(`WINTER20 expired on ${eve_day_short('en', '2026-11-30')}.`)).toBeVisible()
    },
}

export const WrongRoute = {
    args: { discount: refused('wrong_route') },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('WINTER20 doesn’t apply to this route.')).toBeVisible()
    },
}

export const AllianceLogistics = {
    args: { discount: refused('alliance') },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Alliance logistics is already at cost, so codes don’t apply.')).toBeVisible()
    },
}

/** A code typed before the haul can be priced. */
export const Waiting = {
    args: { discount: null, pending: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('The code is checked once the haul is priced.')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Remove code' })).toBeNull()
    },
}
