import { expect, userEvent, within } from 'storybook/test'
import ExportsStations from '@components/blocks/idle_assets/ExportsStations.astro'
import { exports_board } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

/** Every station has a dialog, so look inside the one that opened. */
const offer_form = async (page: ReturnType<typeof within>, place: string) =>
    within((await page.findByRole('heading', { name: `Buy hangars in ${place}` })).closest('[role="dialog"]') as HTMLElement)

export default {
    title: 'Features/Assets/ExportsStations',
    component: ExportsStations,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'Freight › Exports for a freighter pilot: rounded station totals, never whose they are, and an offer to make. Hidden for now (docs/idle-assets.md).' } },
    },
    args: { board: exports_board },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const page = within(canvasElement.ownerDocument.body)
        await expect(canvas.getByRole('link', { name: 'Hek' })).toHaveAttribute('href', '/market/freight/exports/7/')
        await expect(canvas.getByText('3 of 40 pilots are selling')).toBeInTheDocument()
        await userEvent.click(canvas.getByRole('button', { name: /^Make an offer, Hek/ }))
        const form = await offer_form(page, 'Hek')
        await expect(await form.findByText('2.35B ISK')).toBeInTheDocument()
        await expect(form.getByText('79.3M ISK')).toBeInTheDocument()
        await expect(form.getByText('274M ISK')).toBeInTheDocument()
        await expect(form.getByText('471,000 m³')).toBeInTheDocument()
        await expect(await form.findByRole('button', { name: 'Offer it to 40 pilots' })).toBeInTheDocument()
    },
}

/** A small hangar: the budget is more than everything there costs. */
export const SmallStation = {
    args: { board: { ...exports_board, offers: [] } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const page = within(canvasElement.ownerDocument.body)
        await expect(canvas.queryByText('Your offers')).toBeNull()
        await userEvent.click(canvas.getByRole('button', { name: /^Make an offer, Amarr/ }))
        const form = await offer_form(page, 'Amarr')
        await expect(await form.findByText('765M ISK')).toBeInTheDocument()
        await expect(form.getByText('1,200,000 m³')).toBeInTheDocument()
    },
}

export const Empty = {
    args: { board: { ...exports_board, stations: [], offers: [] } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Nothing to buy yet')).toBeInTheDocument()
    },
}
