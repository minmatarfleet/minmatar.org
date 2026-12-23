import { expect, within } from 'storybook/test'
import CorporationHowWeFly from '@components/blocks/CorporationHowWeFly.astro'
import { corporation_page } from '../../../fixtures/features/corporation_page'

export default {
    title: 'Features/Corporations and tribes/CorporationHowWeFly',
    component: CorporationHowWeFly,
    parameters: {
        docs: {
            description: {
                component: "How a corporation flies, on the About tab of its page: its ships, a typical pilot's month, the size of its fights and the roles its pilots fill. On a phone the ships slide sideways, and the last two share one place.",
            },
        },
    },
    argTypes: {
        corporation: { control: 'object', description: 'CorporationInfo: uses `about` and `public_summary`.' },
    },
    args: { corporation: corporation_page() },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Tempest Fleet Issue')).toBeVisible()
        await expect(canvas.getByRole('heading', { name: "A typical pilot's month" })).toBeVisible()
        await expect(canvas.getByText('Remote repair')).toBeInTheDocument()
    },
}

export const ShipsOnly = {
    args: { corporation: corporation_page({ public_summary: null, about: { hulls: corporation_page().about?.hulls } }) },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).queryByRole('heading', { name: "A typical pilot's month" })).toBeNull()
    },
}
