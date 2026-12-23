import { expect, within } from 'storybook/test'
import LandingCards from '@components/blocks/LandingCards.astro'
import { industry_landing, market_landing, ships_landing, ships_landing_without_srp } from '../../../fixtures/features/landing'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/LandingCards',
    component: LandingCards,
    parameters: {
        docs: {
            description: {
                component: 'Every link of a landing page (`/market/`, `/ships/`, `/industry/`, `/alliance/`) on one screen. The whole card is the link. The cards come from `helpers/landing_cards.ts`; set `brightness` so a new picture is no brighter than the others.',
            },
        },
    },
    argTypes: {
        cards: { control: 'object', description: 'Two to five cards. More than three make a row of two, then the rest.' },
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
