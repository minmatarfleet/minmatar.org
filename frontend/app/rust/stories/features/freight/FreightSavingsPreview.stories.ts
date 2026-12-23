import { expect, within } from 'storybook/test'
import FreightSavingsPreview from '@components/blocks/freight/FreightSavingsPreview.astro'
import { freight_savings_quote, freight_settings_preview_lanes } from '../../../fixtures/features/freight-settings'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightSavingsPreview',
    component: FreightSavingsPreview,
    parameters: {
        docs: {
            description: {
                component: 'Freight settings, Collateral & savings: the checkout preview beside the settings. A full load on one lane at 3.5B collateral (the pilot quote, `GET /api/freight/quote`), its reward and the "Cheaper than PushX" and "Cheaper than Black Frog" rows, each only when that competitor would charge more. Warns when Show savings is off.',
            },
        },
    },
    argTypes: {
        quote: { control: 'object', description: '`FreightQuote` or null.' },
    },
    args: {
        quote: freight_savings_quote,
        lanes: freight_settings_preview_lanes,
        selected: '30000142-30003067',
        url: '/partials/freight_settings_component/?part=savings_preview',
    },
}

export const BothCompetitors = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Cheaper than PushX')).toBeInTheDocument()
        await expect(canvas.getByText('258,600,000')).toBeInTheDocument()
        await expect(canvas.getByText('(65%)')).toBeInTheDocument()
        await expect(canvas.getByText('Cheaper than Black Frog')).toBeInTheDocument()
        await expect(canvas.queryByText(/checkout hides these rows/)).toBeNull()
    },
}

export const SavingsHidden = {
    args: { quote: { ...freight_savings_quote, show_savings: false, blackfrog_estimate: null } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByText('Cheaper than Black Frog')).toBeNull()
        await expect(canvas.getByText('Show savings is off, so checkout hides these rows.')).toBeInTheDocument()
    },
}
