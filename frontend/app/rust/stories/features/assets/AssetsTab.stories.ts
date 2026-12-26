import { expect, within } from 'storybook/test'
import AssetsTab from '@components/blocks/idle_assets/AssetsTab.astro'
import { alliance_overview, idle_assets, my_overview, needed_items, nothing_idle, offered_hangar } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

const mine = { tab: 'mine' as const, by: 'character' as const, find: '' }

export default {
    title: 'Features/Assets/AssetsTab',
    component: AssetsTab,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: 'One Assets tab: every ship of the pilot, their corporation or the alliance, why some are idle, and the list grouped by who, where or what.' } },
    },
    args: { assets: { query: mine, overview: my_overview, mine: { ...idle_assets, hangars: [offered_hangar] } } },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /All ships\s*46\s*9\.4B/ })).toHaveAttribute('aria-current', 'true')
        await expect(canvas.getByRole('link', { name: /Wrong place/ })).toHaveAttribute('href', '/assets/?reason=wrong_place')
        // Nothing in asset safety, so nothing to open.
        await expect(canvas.queryByRole('link', { name: /Asset safety/ })).toBeNull()
        await expect(canvas.getByRole('radio', { name: 'Character' })).toBeChecked()
        await expect(canvas.getByText('Mira Scouts')).toBeInTheDocument()
        await expect(canvas.getByText('Mira Trades')).toBeInTheDocument()
    },
}

/** One reason picked on Mine: where each ship goes and how. */
export const WrongPlace = {
    args: { assets: { query: { ...mine, reason: 'wrong_place' }, overview: my_overview, mine: idle_assets } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Plan the jump' })).toHaveAttribute('href', expect.stringContaining('/universe/jump-planner/'))
        await expect(canvas.getAllByRole('link', { name: 'Haul it' })).toHaveLength(2)
        await expect(canvas.getByRole('link', { name: /All ships/ })).toHaveAttribute('href', '/assets/')
    },
}

export const Alliance = {
    args: { assets: { query: { tab: 'alliance', by: 'corporation', find: '' }, overview: alliance_overview } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: /Rattini Tribe/ })).toHaveAttribute('href', '/assets/alliance/?corporation=98681714')
        await expect(canvas.getByRole('radio', { name: 'Ship' })).toBeInTheDocument()
    },
}

/** Opened from Alliance: whose ships these are, and the way back. */
export const OneCorporation = {
    args: { assets: { query: { tab: 'alliance', by: 'pilot', find: '', corporation: 98681714 }, overview: { ...my_overview, corporation_id: 98681714, corporation_name: 'Rattini Tribe' } } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Rattini Tribe' })).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'All corporations' })).toHaveAttribute('href', '/assets/alliance/')
    },
}

/** The other list on Corporation and Alliance. */
export const Items = {
    args: { assets: { query: { tab: 'alliance', by: 'corporation', find: '', items: true }, items: needed_items } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Mega Pulse Laser II')).toBeInTheDocument()
    },
}

/** No character shares its assets yet. */
export const Unseen = {
    args: { assets: { query: mine, overview: { ...my_overview, ships: 0, worth: 0, groups: [], reasons: [] }, mine: { ...nothing_idle, assets_seen: false } } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('search')).toBeNull()
    },
}
