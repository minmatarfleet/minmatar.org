import { expect, userEvent, within } from 'storybook/test'
import AssetsIdle from '@components/blocks/idle_assets/AssetsIdle.astro'
import { hek_sale, idle_assets, many_to_bring, nothing_idle } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsIdle',
    component: AssetsIdle,
    parameters: {
        layout: 'fullscreen',
        docs: {
            description: {
                component: '`/assets/` for the pilot who owns them: ships to bring to staging, items our fitting orders still have to buy with the contract that sells them, and what is left by place. Hidden for now (docs/idle-assets.md).',
            },
        },
    },
    argTypes: { assets: { control: 'object', description: '`IdleAssets`.' } },
    args: { assets: idle_assets },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '2 Typhoons' })).toBeInTheDocument()
        await expect(canvas.getByText('Frarn to Amamake')).toBeInTheDocument()
        const jump = canvas.getAllByRole('link', { name: 'Plan the jump', hidden: true })
        await expect(jump).toHaveLength(1)
        await expect(jump[0]).toHaveAttribute('href', '/universe/jump-planner/?ship=19720&pilot=2112625428&from=30002512&to=30002537')
        await expect(canvas.getAllByRole('link', { name: 'Send by freight', hidden: true })[0]).toHaveAttribute('href', '/market/freight/calculator/?to=1022167642188&m3=100000&collateral=420000000')
        await expect(canvas.getByText('A structure we can’t read')).toBeInTheDocument()
        await expect(canvas.getByText(/to free it/)).toBeInTheDocument()
    },
}

/** Four cards, the rest behind one press. */
export const ManyShips = {
    args: { assets: { ...idle_assets, bring: many_to_bring } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('heading', { name: 'Hurricane' })).toBeNull()
        await userEvent.click(canvas.getByRole('button', { name: '2 more ships' }))
        await expect(await canvas.findByRole('heading', { name: 'Hurricane' })).toBeInTheDocument()
    },
}

export const NothingIdle = {
    args: { assets: nothing_idle },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Nothing sitting idle')).toBeInTheDocument()
    },
}

/** The site has never read this pilot's assets. */
export const NotShared = {
    args: { assets: { ...nothing_idle, assets_seen: false } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Share your assets' })).toHaveAttribute('href', '/account/')
    },
}

/** The ships left the hangar once they were contracted; the contract still shows. */
export const Contracted = {
    args: { assets: { ...nothing_idle, sales: [{ ...hek_sale, ready: true }] } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Contract it to Vyra Kell' })).toBeInTheDocument()
        await expect(canvas.getByText('Contract ready. Vyra Kell accepts it in game.')).toBeInTheDocument()
        await expect(canvas.queryByText('Nothing sitting idle')).toBeNull()
    },
}
