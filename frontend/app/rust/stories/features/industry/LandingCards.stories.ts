import { expect, within } from 'storybook/test'
import LandingCards from '@components/blocks/LandingCards.astro'
import { industry_landing, market_landing, market_landing_with_ship_orders, ships_landing, ships_landing_without_srp } from '../../../fixtures/features/landing'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/LandingCards',
    component: LandingCards,
    parameters: {
        docs: {
            description: {
                component: 'Every link of a landing page (`/market/`, `/ships/`, `/industry/`, `/alliance/`) on one screen. The whole card is the link. The cards come from `helpers/landing_cards.ts`; the picture fills the card, so set `brightness` for the name and line to stay readable on it.',
            },
        },
    },
    argTypes: {
        cards: { control: 'object', description: 'Two to six cards. Up to three make one tall row; five make a row of two, then three; six make two rows of three.' },
    },
    args: { cards: market_landing },
}

export const Market = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('link')).toHaveLength(5)
        await expect(canvas.getByText('Restock 17 items and 6 ships.')).toBeVisible()
    },
}

export const SixCards = {
    args: { cards: market_landing_with_ship_orders },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(6)
    },
}

export const FourCards = {
    args: { cards: industry_landing },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(4)
    },
}

export const ThreeCards = {
    args: { cards: ships_landing },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(3)
    },
}

export const TwoCards = {
    args: { cards: ships_landing_without_srp },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getAllByRole('link')).toHaveLength(2)
    },
}
