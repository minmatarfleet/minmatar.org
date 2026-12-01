import { expect, within } from 'storybook/test'
import FreightQuoteResult from '@components/blocks/freight/FreightQuoteResult.astro'
import {
    blocked_station_freight_error,
    core_freight_quote,
    corporation_freight_quote,
    freeform_freight_quote,
    not_served_freight_error,
    urgent_express_freight_quote,
} from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/FreightQuoteResult',
    component: FreightQuoteResult,
    parameters: {
        docs: {
            description: {
                component: [
                    'The freight calculator\'s quote at `/market/freight/calculator/`, rendered on the server beside the form (`/partials/freight_quote_component`). Standard service pays the cheaper of the lane\'s core route and a freeform quote (`kind` says which won); corporation service (`service: corporation`) is the trip at cost for a listed corporation. Express adds a fee and short windows; Urgent pings the Freighters. Both go in the contract description.',
                    'The summary keeps one number per row: rate, route with security, distance and cynos, the PushX comparison and the collateral limit. Copy contract details puts the contract fields on the clipboard; Contract steps submits the calculator form to the step-by-step page. How a price is built is explained in the page FAQ, not in the quote.',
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
        await expect(canvas.getByText('Standard')).toBeVisible()
        await expect(canvas.getAllByText('55,100,000')[0]).toBeVisible()
        await expect(canvas.getByText('12.26 LY · 2 cynos')).toBeVisible()
        await expect(canvas.getByText('86% less')).toBeVisible()
        await expect(canvas.getByText('10,000,000,000')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Copy contract details' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Contract steps' })).toHaveAttribute('form', 'freight-calculator-form')
        // How a price is built lives in the FAQ, not in the quote.
        await expect(canvas.queryByText('How this is priced')).toBeNull()
    },
}

export const CoreRoute = {
    args: { quote: core_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Core route')).toBeVisible()
        await expect(canvas.getByText('Standard')).toBeVisible()
        await expect(canvas.getAllByText('55,000,000')[0]).toBeVisible()
        await expect(canvas.queryByText('Fuel out')).toBeNull()
    },
}

export const CorporationService = {
    args: { quote: corporation_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Corporation · RAT')).toBeVisible()
        // One service tag: no Core route / Freeform tag at cost.
        await expect(canvas.queryByText('Freeform')).toBeNull()
        await expect(canvas.getByText('No limit')).toBeVisible()
        await expect(canvas.getByText(/For corporation: RAT/)).toBeInTheDocument()
    },
}

export const UrgentExpress = {
    args: { quote: urgent_express_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Express')).toBeVisible()
        await expect(canvas.getByText('Urgent')).toBeVisible()
        await expect(canvas.getAllByText('192,900,000')[0]).toBeVisible()
        // The description tag the contract sync reads, and the short windows.
        await expect(canvas.getByText(/Description: URGENT EXPRESS/)).toBeInTheDocument()
        await expect(canvas.getByText(/Expiration: 1 Days/)).toBeInTheDocument()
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
