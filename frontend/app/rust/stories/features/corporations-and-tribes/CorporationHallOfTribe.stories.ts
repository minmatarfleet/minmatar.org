import { expect, waitFor, within } from 'storybook/test'
import CorporationHallOfTribe from '@components/blocks/CorporationHallOfTribe.astro'
import { corporation_page } from '../../../fixtures/features/corporation_page'

export default {
    title: 'Features/Corporations and tribes/CorporationHallOfTribe',
    component: CorporationHallOfTribe,
    parameters: {
        docs: {
            description: {
                component: "The pilots with the most fleets, kills and fleets led, on the People tab of a corporation's page. On a phone the lists share one place, with buttons to switch.",
            },
        },
    },
    argTypes: {
        corporation: { control: 'object', description: 'CorporationInfo: uses `about.leaderboards`.' },
    },
    args: { corporation: corporation_page() },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getAllByText('Casper Sullivan')).toHaveLength(3)
        const kills = canvasElement.querySelectorAll<HTMLButtonElement>('.phone-tabs button')[1]
        kills.click()
        await waitFor(() => expect(kills).toHaveAttribute('aria-pressed', 'true'))
        await expect(canvasElement.querySelectorAll('.phone-tabs button')[0]).toHaveAttribute('aria-pressed', 'false')
    },
}

/** Nobody has led a fleet or has a kill yet: one list, and nothing to switch. */
export const OneList = {
    args: {
        corporation: corporation_page({
            about: { ...corporation_page().about!, leaderboards: { ...corporation_page().about!.leaderboards!, kills: [], fleets_led: [] } },
        }),
    },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Most fleets')).toBeInTheDocument()
        await expect(canvasElement.querySelector('.phone-tabs')).toBeNull()
    },
}
