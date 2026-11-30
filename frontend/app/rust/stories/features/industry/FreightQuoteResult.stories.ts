import { expect, within } from 'storybook/test'
import FreightQuoteResult from '@components/blocks/freight/FreightQuoteResult.astro'
import {
    blocked_station_freight_error,
    core_freight_quote,
    freeform_freight_quote,
    not_served_freight_error,
} from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/FreightQuoteResult',
    component: FreightQuoteResult,
    parameters: {
        docs: {
            description: {
                component: [
                    'The freight calculator\'s quote at `/market/freight/calculator/`, rendered on the server beside the form (`/partials/freight_quote_component`). The backend prices the cheaper of the lane\'s core route and a freeform quote; `kind` says which one won and `rate` whether the pilot pays the alliance or the public rate.',
                    'The summary keeps one number per row: rate, route with security, distance and cynos, the PushX comparison and the collateral limit. Copy contract details puts the contract fields on the clipboard; Contract steps submits the calculator form to the step-by-step page. "How this is priced" holds the trip cost, the haul and the jumps.',
                    'A haul the backend can\'t quote shows its error by `code`; with nothing picked yet the panel asks for both ends and the volume.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        quote: { control: 'object', description: '`FreightQuote` from `GET /api/freight/quote`.' },
        error: { control: 'object', description: '`FreightQuoteError`: the 400 body, with a stable `code`.' },
    },
    args: { quote: freeform_freight_quote, error: null },
}

export const Freeform = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Freeform')).toBeVisible()
        await expect(canvas.getByText('Public rate')).toBeVisible()
        await expect(canvas.getAllByText('55,100,000')[0]).toBeVisible()
        await expect(canvas.getByText('12.26 LY · 2 cynos')).toBeVisible()
        await expect(canvas.getByText('86% less')).toBeVisible()
        await expect(canvas.getByText('10,000,000,000')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Copy contract details' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Contract steps' })).toHaveAttribute('form', 'freight-calculator-form')
        // The trip working sits behind "How this is priced".
        await expect(canvas.getByText('How this is priced')).toBeVisible()
        await expect(canvas.getByText('Fuel home')).not.toBeVisible()
    },
}

export const CoreRouteAllianceRate = {
    args: { quote: core_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Core route')).toBeVisible()
        await expect(canvas.getByText('Alliance rate')).toBeVisible()
        await expect(canvas.getAllByText('25,000,000')[0]).toBeVisible()
        await expect(canvas.getByText('No limit')).toBeVisible()
        await expect(canvas.queryByText('Fuel out')).toBeNull()
    },
}

export const NotServed = {
    args: { quote: null, error: not_served_freight_error },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('We don’t deliver there')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Copy contract details' })).toBeNull()
    },
}

export const BlockedStation = {
    args: { quote: null, error: blocked_station_freight_error },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Jump freighters can’t dock at that station')).toBeVisible()
        await expect(canvas.getByText(/Minmatar Station: Kickout, horizontal/)).toBeVisible()
    },
}

export const NothingPicked = {
    args: { quote: null, error: null },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pick both ends and the volume to see a price.')).toBeVisible()
    },
}
