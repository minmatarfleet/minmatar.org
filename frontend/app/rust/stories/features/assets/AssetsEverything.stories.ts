import { expect, userEvent, waitFor, within } from 'storybook/test'
import AssetsEverything from '@components/blocks/idle_assets/AssetsEverything.astro'
import { all_assets } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsEverything',
    component: AssetsEverything,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: '`/assets/everything/`: every ship of the pilot\'s own, by place. A place opens into its ships; the search looks through systems, stations and ships.',
            },
        },
    },
    argTypes: { assets: { control: 'object', description: '`AllAssets`.' } },
    args: { assets: all_assets },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const hek = canvas.getByRole('button', { name: 'Hek' })
        await userEvent.click(hek)
        await waitFor(() => expect(hek).toHaveAttribute('aria-expanded', 'true'))
        await waitFor(() => expect(canvas.getByText('Hurricane')).toBeVisible())
        await expect(canvas.queryByRole('button', { name: 'Ofstold' })).toBeNull()
        await userEvent.click(canvas.getByRole('button', { name: '2 more places' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Ofstold' })).toBeVisible())
    },
}

export const Search = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const find = canvas.getByRole('searchbox', { name: 'Find a ship or a place' })
        await userEvent.type(find, 'ofstold')
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Ofstold' })).toBeVisible())
        await waitFor(() => expect(canvas.queryByRole('button', { name: 'Hek' })).toBeNull())
        await userEvent.clear(find)
        await userEvent.type(find, 'nyx')
        await waitFor(() => expect(canvas.getByText('No ship or place matches')).toBeVisible())
    },
}

export const NoShips = {
    args: { assets: { ...all_assets, hangars: [] } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No ships')).toBeInTheDocument()
    },
}
