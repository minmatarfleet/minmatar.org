import { expect, screen, userEvent, within } from 'storybook/test'
import FreightQuoteResult from '@components/blocks/freight/FreightQuoteResult.astro'
import {
    blocked_station_freight_error,
    collateral_over_cap_freight_error,
    core_freight_quote,
    core_freight_quote_minimum,
    corporation_freight_quote,
    discounted_freight_quote,
    freeform_freight_quote,
    no_savings_freight_quote,
    urgent_express_freight_quote,
} from '../../../fixtures/features/freight'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightQuoteResult',
    component: FreightQuoteResult,
    parameters: {
        docs: {
            description: {
                component: [
                    '"Your haul", the freight checkout\'s summary at `/market/freight/calculator/`, rendered on the server beside the steps (`/partials/freight_quote_component`). Standard service pays the cheaper of the lane\'s standard route and freeform (`kind` says which won); alliance logistics (`service: corporation`) is the trip at cost, issued from the CEO\'s corporation.',
                    'The reward is broken into one line each: Fuel, Cyno cost, Gate cost (only on a haul into a hub), Cargo size, Collateral and Express, with the working in a tooltip. A standard route prices per m³, so its Fuel and Cyno cost read Included. Below the reward, Saved vs PushX and Saved vs Black Frog show when the settings show savings and the other service is dearer.',
                    '"Get contract instructions" opens the contract fields in game order with Copy buttons. A quote error links to the field that caused it; with nothing picked yet the summary asks for both ends and the volume. On a phone the reward and the button dock at the bottom of the screen.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        quote: { control: 'object', description: '`FreightQuote` from `GET /api/freight/quote`.' },
        error: { control: 'object', description: '`FreightQuoteError`: the 400 body, with a stable `code`.' },
        needs_volume: { control: 'boolean', description: 'A per-m³ lane quoted before the pilot typed a volume.' },
        needs_collateral: { control: 'boolean', description: 'No collateral (or 0) typed: no price and no contract instructions.' },
    },
    args: { quote: freeform_freight_quote, error: null, needs_volume: false },
}

export const Freeform = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Freeform · full load')).toBeVisible()
        await expect(canvas.getByText('350,000 m³ · 3.5B collateral')).toBeVisible()
        // Fuel is out and home; Cyno cost the cynos; Cargo size the hauler's pay.
        await expect(canvas.getByRole('button', { name: 'Fuel' })).toHaveAttribute('data-tippy-content', expect.stringContaining('Fuel home · 8.6 LY'))
        await expect(canvas.getByText('66,400,000')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Cyno cost' })).toHaveAttribute('data-tippy-content', expect.stringContaining('Cynos · 2 × 7,500,000'))
        // No highsec gates on this lane, so no line for them.
        await expect(canvas.queryByRole('button', { name: 'Gate cost' })).toBeNull()
        await expect(canvas.getByText('141,400,000')).toBeVisible()
        await expect(canvas.getByText('Saved vs PushX')).toBeVisible()
        await expect(canvas.getByText('258,600,000')).toBeVisible()
        await expect(canvas.getByText('(65%)')).toBeVisible()
        await expect(canvas.getByText('Saved vs Black Frog')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Get contract instructions' })).toBeEnabled()
    },
}

/** A haul into Jita: the gates from the lowsec exit are their own line. */
export const IntoAHub = {
    args: {
        quote: {
            ...freeform_freight_quote,
            highsec_gates: 3,
            reward: freeform_freight_quote.reward + 30_000_000,
            breakdown: { ...freeform_freight_quote.breakdown, highsec: 30_000_000 },
        },
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Gate cost' })).toHaveAttribute('data-tippy-content', expect.stringContaining('Highsec gates · 3'))
        await expect(canvas.getByText('30,000,000')).toBeVisible()
        await expect(canvas.getByText('15,000,000')).toBeVisible()
    },
}

export const StandardRoute = {
    args: { quote: core_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Standard route')).toBeVisible()
        // Fuel and cynos are in the price per m³.
        await expect(canvas.getAllByText('Included')).toHaveLength(2)
        await expect(canvas.getByRole('button', { name: 'Cargo size' })).toHaveAttribute('data-tippy-content', expect.stringContaining('450 ISK/m³'))
        await expect(canvas.getByText('9,000,000')).toBeVisible()
        await expect(canvas.getByText('24,000,000')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Cargo size' }).getAttribute('data-tippy-content')).not.toContain('Minimum')
        await expect(canvas.queryByText(/Minimum fee applies/)).toBeNull()
    },
}

export const StandardRouteMinimumFee = {
    args: { quote: core_freight_quote_minimum },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        // 40,000 m³ at 450 ISK/m³ is 18M: the 60M minimum is the price, and says so.
        const tip = canvas.getByRole('button', { name: 'Cargo size' }).getAttribute('data-tippy-content') ?? ''
        await expect(tip).toContain('Minimum fee')
        await expect(tip).toContain('60,000,000')
        await expect(tip).toContain('Minimum applies under')
        await expect(tip).toContain('133,334 m³')
        await expect(canvas.getByText('75,000,000')).toBeVisible()
        // Visible without a hover: the pilot who changes the volume and sees no change reads why.
        await expect(canvas.getByText('Minimum fee applies under 133,334 m³')).toBeVisible()
    },
}

export const AllianceLogistics = {
    args: { quote: urgent_express_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Alliance logistics')).toBeVisible()
        await expect(canvas.getByText('Urgent')).toBeVisible()
        // At cost: no hauler pay, collateral free; Express is its own line.
        await expect(canvas.getByRole('button', { name: 'Cargo size' })).toHaveAttribute('data-tippy-content', expect.stringContaining('none: at cost'))
        await expect(canvas.getByRole('button', { name: 'Express' })).toBeVisible()
        await expect(canvas.getByText('150,000,000')).toBeVisible()
        await expect(canvas.getByText('199,400,000')).toBeVisible()
    },
}

export const ContractInstructions = {
    args: { quote: urgent_express_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Get contract instructions' }))
        const dialog = within(await screen.findByRole('dialog'))
        await expect(dialog.getByRole('heading', { name: 'Contract instructions' })).toBeInTheDocument()
        await expect(dialog.getByText('Rattini Tribe (corporation contract)')).toBeInTheDocument()
        await expect(dialog.getAllByText('Huola - Bombeldo\'s Freeport Factory')[0]).toBeInTheDocument()
        await expect(dialog.getAllByText('URGENT EXPRESS')[0]).toBeInTheDocument()
        await expect(dialog.getByRole('button', { name: 'Copy Reward' })).toBeInTheDocument()
        await expect(dialog.getByRole('button', { name: 'Copy all' })).toBeInTheDocument()
        await expect(dialog.getByText(/URGENT in the description pings the Freighters/)).toBeInTheDocument()
    },
}

export const SavingsHidden = {
    args: { quote: no_savings_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('141,400,000')).toBeVisible()
        await expect(canvas.queryByText('Saved vs PushX')).toBeNull()
        await expect(canvas.queryByText('Saved vs Black Frog')).toBeNull()
    },
}

export const CorporationAtCost = {
    args: { quote: corporation_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Collateral' })).toHaveAttribute('data-tippy-content', expect.stringContaining('Free for alliance logistics'))
        await expect(canvas.queryByText('Urgent')).toBeNull()
    },
}

export const CollateralOverLimit = {
    args: { quote: null, error: collateral_over_cap_freight_error },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Fix the marked field to see a price.')).toBeVisible()
        await expect(canvas.getByRole('link', { name: /Collateral: Over the collateral limit/ })).toHaveAttribute('href', '#freight-collateral')
        await expect(canvas.getByRole('button', { name: 'Get contract instructions' })).toBeDisabled()
    },
}

export const BlockedStation = {
    args: { quote: null, error: blocked_station_freight_error },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Route: Jump freighters can’t dock at that station/ })).toBeVisible()
    },
}

export const NeedsVolume = {
    args: { quote: core_freight_quote, needs_volume: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Type the volume to see a price.')).toBeVisible()
        await expect(canvas.queryByText('24,000,000')).toBeNull()
    },
}

/** No collateral typed: no price, and the contract button stays off, so no contract goes out uncovered. */
export const NeedsCollateral = {
    args: { quote: core_freight_quote, needs_collateral: true },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Type the collateral to see a price.')).toBeVisible()
        await expect(canvas.queryByText('24,000,000')).toBeNull()
        await expect(canvas.getByRole('button', { name: 'Get contract instructions' })).toBeDisabled()
    },
}

export const NothingPicked = {
    args: { quote: null, error: null },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Pick both ends and the volume to see a price.')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Get contract instructions' })).toBeDisabled()
    },
}

/** A discount code: its own line, the full price struck through, and the quote logged when the instructions open. */
export const DiscountCode = {
    args: { quote: discounted_freight_quote },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'WINTER20 (20% off)' })).toBeVisible()
        await expect(canvas.getByText('−4,800,000')).toBeVisible()
        await expect(canvas.getByText('19,200,000')).toBeVisible()
        await expect(canvas.getByText('Full price').closest('s')).toHaveTextContent('24,000,000')
        const instructions = canvas.getByRole('button', { name: 'Get contract instructions' })
        await expect(instructions).toHaveAttribute('hx-post', expect.stringContaining('freight_discount_use_component'))
        await expect(instructions).toHaveAttribute('hx-vals', expect.stringContaining('"discount_code":"WINTER20"'))
    },
}
