import { expect, fireEvent, userEvent, waitFor, within } from 'storybook/test'
import LoyaltyBuy from '@components/blocks/loyalty/LoyaltyBuy.astro'
import type { BuyPage } from '@helpers/loyalty_trade'
import { loyalty_buy_options, loyalty_purchase, loyalty_trade_currency } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

const page: BuyPage = {
    currency: loyalty_trade_currency,
    signed_in: true,
    options: loyalty_buy_options,
    purchase: null,
    purchases: [],
    turned_down: false,
}
const order = (changes: Partial<typeof loyalty_purchase>) => ({ page: { ...page, options: null, purchase: { ...loyalty_purchase, ...changes } } })

export default {
    title: 'Features/Industry/LoyaltyBuy',
    component: LoyaltyBuy,
    parameters: {
        docs: {
            description: {
                component: [
                    'Buying LP, or the blueprints it pays for, from us (`/industry/loyalty/buy/`): the form, then the order\'s steps with what to copy into the ISK contract.',
                    'Buyers from outside the alliance get a help ticket first, and without Discord the button asks them to connect it. The sums match `quote()` in `backend/industry/helpers/lp_purchases.py`, which refuses an order with another total.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        page: { control: 'object', description: 'What `fetch_buy_page()` returned.' },
        login_url: { control: 'text', description: 'Where a pilot signs in or connects Discord.' },
        error: { control: 'text', description: 'Why the last press didn\'t work.' },
        picked: { control: 'object', description: 'What the pilot had picked when it didn\'t work.' },
        tries: { control: 'number', description: 'How often the page has looked for the ticket\'s Discord thread.' },
    },
    args: { page, login_url: '#' },
}

export const Blueprints = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'More Tempest Fleet Issue' }))
        await userEvent.click(canvas.getByRole('button', { name: 'More Stabber Fleet Issue' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Buy 118,000 LP' })).toBeEnabled())
        await userEvent.click(canvas.getByRole('radio', { name: /Blueprints/ }))
        // 88.5M for the LP, 25M for the LP store and the 10% fee on the LP.
        await waitFor(() => expect(canvas.getByText('122,350,000')).toBeVisible())
        await expect(canvas.getByRole('button', { name: 'Buy 2 blueprints' })).toBeVisible()
    },
}

export const VolumeDiscount = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const amount = canvas.getByRole('textbox', { name: 'LP' })
        await fireEvent.change(amount, { target: { value: '5000000' } })
        // The whole order at 740, not only the part above 5M.
        await waitFor(() => expect(canvasElement.querySelector('.trade-panel__total b')).toHaveTextContent('3,700,000,000'))
        await expect(canvas.getByText('5M+').closest('li')).toHaveClass('is-current')
    },
}

export const ConnectDiscordFirst = {
    args: { page: { ...page, options: { ...loyalty_buy_options, needs_ticket: true, has_discord: false } } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Open a ticket' })).toBeVisible()
    },
}

export const SendTheIsk = {
    args: order({}),
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Send the ISK in a contract' })).toBeVisible()
        await expect(canvas.getAllByRole('button', { name: /^Copy/ })).toHaveLength(3)
    },
}

export const TicketOpen = {
    args: order({ status: 'answering', uses_ticket: true, contract_to: '', ticket_url: 'https://discord.com/channels/1/2' }),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: /Open the ticket/ })).toBeVisible()
    },
}

export const Filled = {
    args: order({ status: 'completed' }),
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Boreal Foundry has your LP' })).toBeVisible()
    },
}
