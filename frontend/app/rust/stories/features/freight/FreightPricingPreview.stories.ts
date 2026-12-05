import { expect, within } from 'storybook/test'
import FreightPricingPreview from '@components/blocks/freight/FreightPricingPreview.astro'
import { freight_pricing_preview, freight_settings_preview_lanes } from '../../../fixtures/features/freight-settings'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/FreightPricingPreview',
    component: FreightPricingPreview,
    parameters: {
        docs: {
            description: {
                component: 'Freight settings, Freeform pricing: the checkout preview beside the settings. A sample freeform haul (`GET /api/freight/manage/pricing/preview`) in the lines a pilot sees in checkout: Fuel (out and home), Cyno cost (cynos × fee), Gate cost (into a hub only), Cargo size, Collateral, then the reward. The lane select reloads it from the settings partial.',
            },
        },
    },
    argTypes: {
        preview: { control: 'object', description: '`FreightPricingPreview` or null.' },
        lanes: { control: 'object', description: '`FreightPreviewLane[]` from the standard routes.' },
    },
    args: {
        preview: freight_pricing_preview,
        cyno_fee: 8_000_000,
        lanes: freight_settings_preview_lanes,
        selected: '30000142-30003067',
        url: '/partials/freight_settings_component/?part=pricing_preview',
    },
}

export const JitaToHuola = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Out · 17 LY')).toBeInTheDocument()
        await expect(canvas.getByText('Home · 8.6 LY')).toBeInTheDocument()
        await expect(canvas.getByText('2 cynos × 8,000,000')).toBeInTheDocument()
        await expect(canvas.getByText('142,400,000')).toBeInTheDocument()
        await expect(within(canvas.getByRole('combobox', { name: 'Sample haul' })).getByRole('option', { name: 'Jita → Huola' })).toHaveAttribute('selected')
    },
}

export const PreviewFailed = {
    args: { preview: null, error: 'The preview did not load. Save still works.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('status')).toHaveTextContent('The preview did not load')
        await expect(canvas.queryByText('Reward')).toBeNull()
    },
}
