import { expect, userEvent, waitFor, within } from 'storybook/test'
import AssetsOthers from '@components/blocks/idle_assets/AssetsOthers.astro'
import { capital_pilots, far_doctrine_ships, idle_capitals, needed_items } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsOthers',
    component: AssetsOthers,
    parameters: {
        layout: 'fullscreen',
        docs: { description: { component: '`/assets/corporation/` for CEOs and directors and `/assets/alliance/` for organizers: idle capitals by place, doctrine ships too far away and items our orders need. A row opens into its pilots, read when it opens. Hidden for now (docs/idle-assets.md).' } },
    },
    args: { assets: { scope: 'alliance', view: 'capitals', capitals: idle_capitals } },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '102 of 193 capitals haven’t flown in 90 days' })).toBeInTheDocument()
        await expect(canvas.queryByRole('columnheader', { name: 'Supers' })).toBeNull()
        const frarn = canvas.getByRole('button', { name: 'Frarn' })
        await expect(frarn.closest('[hx-get]')).toHaveAttribute('hx-get', expect.stringContaining('scope=alliance&view=capitals&id=1022167642190'))
        await userEvent.click(frarn)
        await waitFor(() => expect(frarn).toHaveAttribute('aria-expanded', 'true'))
        await userEvent.click(canvas.getByRole('button', { name: '1 more place' }))
        // Everybody in Dal flies theirs, so there is nothing to open.
        await waitFor(() => expect(canvas.getByText('Dal')).toBeVisible())
        await expect(canvas.queryByRole('button', { name: 'Dal' })).toBeNull()
    },
}

/** Superusers get a column for supercarriers and titans. */
export const Superuser = {
    args: { assets: { scope: 'alliance', view: 'capitals', capitals: { ...idle_capitals, sees_supers: true } } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('columnheader', { name: 'Supers' })).toBeInTheDocument()
    },
}

export const DoctrineShips = {
    args: { assets: { scope: 'alliance', view: 'doctrine-ships', ships: far_doctrine_ships } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '110 doctrine ships are too far away to fly' })).toBeInTheDocument()
        await expect(canvas.getByRole('columnheader', { name: 'Siseide' })).toBeInTheDocument()
    },
}

export const Items = {
    args: { assets: { scope: 'corporation', view: 'items', items: needed_items } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Buy these from our own pilots first' })).toBeInTheDocument()
        await expect(canvas.getByRole('link', { name: 'Items' })).toHaveAttribute('href', '/assets/corporation/?view=items')
    },
}

/** One corporation: its pilots straight away, each with the place. */
export const Corporation = {
    args: { assets: { scope: 'corporation', view: 'capitals', capitals: { ...idle_capitals, idle: 15, total: 31 }, pilots: capital_pilots } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '15 of our 31 capitals haven’t flown in 90 days' })).toBeInTheDocument()
        await expect(canvas.getAllByText('Frarn')).toHaveLength(6)
    },
}

export const NothingIdle = {
    args: { assets: { scope: 'alliance', view: 'items', items: { items: [] } } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Our pilots have nothing our orders need')).toBeInTheDocument()
    },
}
