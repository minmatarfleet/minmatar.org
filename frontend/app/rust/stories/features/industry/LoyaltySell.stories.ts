import { expect, userEvent, waitFor, within } from 'storybook/test'
import LoyaltySell from '@components/blocks/loyalty/LoyaltySell.astro'
import type { SellPage } from '@helpers/loyalty_trade'
import { loyalty_sale, loyalty_sale_with_buyer, loyalty_trade_currency } from '../../../fixtures/features/industry'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

const page: SellPage = {
    currency: loyalty_trade_currency,
    signed_in: true,
    can_trade: true,
    characters: [
        { character_id: 634915984, character_name: 'Arda Vell' },
        { character_id: 2112625428, character_name: 'Tovi Karsk' },
    ],
    corporations: [{ id: 98741960, name: 'Boreal Foundry' }, { id: 98429201, name: 'Harrow Logistics' }],
    order: null,
    sales: [{ ...loyalty_sale_with_buyer, status: 'completed', completed_at: '2026-12-14T12:00:00Z' }],
    median_seconds: 28 * 3600,
}

export default {
    title: 'Features/Industry/LoyaltySell',
    component: LoyaltySell,
    parameters: {
        docs: {
            description: {
                component: [
                    'Selling LP to us (`/industry/loyalty/`): signed out it shows the price, then the form, then the sale\'s steps with what to do now. `loyalty_sell_component` swaps it after each press.',
                    'The rows show each character\'s LP once `loyalty_characters_component` answers; without it the pilot types the amount.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        page: { control: 'object', description: 'What `fetch_sell_page()` returned.' },
        login_url: { control: 'text', description: 'Where a pilot signs in.' },
        error: { control: 'text', description: 'Why the last press didn\'t work.' },
        picked: { control: 'object', description: 'What the pilot had picked when it didn\'t work.' },
    },
    args: { page, login_url: '#' },
}

export const Form = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: '+1M' }))
        await userEvent.click(canvas.getByRole('button', { name: '+500K' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Sell 1,500,000 LP' })).toBeEnabled())
        await expect(canvas.getByText('1,050,000,000')).toBeVisible()
        await expect(canvas.getByRole('heading', { name: 'Your sales' })).toBeVisible()
    },
}

export const FromACorporation = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Sell from a corporation' }))
        const corporation = await canvas.findByRole('radio', { name: /Boreal Foundry/ })
        await waitFor(() => expect(corporation).toHaveFocus())
        await userEvent.click(corporation)
        await userEvent.type(canvas.getByLabelText('LP to sell'), '2500000')
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Sell 2,500,000 LP' })).toBeEnabled())
        await expect(canvas.getByText('This character has less LP than that.')).not.toBeVisible()
    },
}

export const SignedOut = {
    args: { page: { ...page, signed_in: false, characters: [], sales: [] } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Sign in to sell' })).toBeVisible()
    },
}

export const FindingABuyer = {
    args: { page: { ...page, order: loyalty_sale } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Finding a buyer' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Withdraw' })).toBeVisible()
    },
}

export const SendYourLP = {
    args: { page: { ...page, order: loyalty_sale_with_buyer } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: `Send your LP by ${eve_day_short('en', '2026-12-24')}` })).toBeVisible()
        await expect(canvas.getByRole('button', { name: "I've sent the LP" })).toBeVisible()
    },
}

export const Paid = {
    args: { page: { ...page, order: page.sales[0] } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '1,260,000,000 ISK is in your wallet' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Sell more LP' })).toBeVisible()
    },
}
