import { expect, within } from 'storybook/test'
import LoyaltyConvert from '@components/blocks/LoyaltyConvert.astro'
import { MILITIAS, plan_conversion } from '@helpers/loyalty_convert'
import { loyalty_currency, loyalty_offers } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

const [tribal, imperial] = MILITIAS
const args_for = (lp: number) => ({ result: plan_conversion(loyalty_offers, lp), militia: tribal, lp, currency: loyalty_currency })

export default {
    title: 'Features/Industry/LoyaltyConvert',
    component: LoyaltyConvert,
    parameters: {
        docs: {
            description: {
                component: [
                    'The Basic view of the LP store page (`/industry/loyalty/offers/`): what the pilot\'s LP makes, the ISK they need to start, and the buy, trade and sell steps. `plan_conversion()` picks the items.',
                    'On phones the amounts sit beside the step titles and "Copy shopping list" stays at the bottom of the screen. Our own militia\'s pilots can also sell the LP to the buyback.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        result: { control: 'object', description: 'What `plan_conversion()` returned.' },
        militia: { control: 'object', description: 'The militia, for its logo and the system of its store.' },
        lp: { control: 'number', description: 'The LP the pilot typed.' },
        currency: { control: 'object', description: 'The LP currency; the buyback line needs its `allow_sell` and rate.' },
    },
    args: args_for(100_000),
}

export const OneItem = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: /^Make 76\.1M\sISK$/ })).toBeVisible()
        await expect(canvas.getByRole('heading', { name: '2. Trade in Hek' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Copy shopping list' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: /^Sell 100,000 LP to us for 70M\sISK$/ })).toBeVisible()
    },
}

export const Blend = {
    args: args_for(5_000_000),
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: /^Make 3\.68B\sISK$/ })).toBeVisible()
        await expect(canvas.getByText('7,660 Cap Booster 3200')).toBeVisible()
        await expect(canvas.getByText('3,064,000 LP')).toBeVisible()
    },
}

export const MoreThanTheMarketTakes = {
    args: args_for(20_000_000),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText(/^Keep the other .* LP for next week\.$/)).toBeVisible()
    },
}

export const NothingToBuy = {
    args: {
        result: plan_conversion(loyalty_offers.map((offer) => ({ ...offer, required_items: [], input_cost_isk: offer.isk_cost })), 100_000),
        militia: imperial,
        currency: null,
    },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '1. Trade in Mehatoor' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Copy shopping list' })).toBeNull()
    },
}

export const TooLittleLp = {
    args: args_for(500),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('You need at least 1,000 LP to make a trade.')).toBeVisible()
    },
}

export const NothingSells = {
    args: { result: { status: 'nothing_sells' } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Nothing sells well enough this week')).toBeVisible()
    },
}

export const NoPrices = {
    args: { result: { status: 'no_prices' } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No Jita prices for this store yet')).toBeVisible()
    },
}
