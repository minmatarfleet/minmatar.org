import { expect, within } from 'storybook/test'
import FreightPopularRoutes from '@components/blocks/freight/FreightPopularRoutes.astro'
import { freight_popular_routes } from '../../../fixtures/features/freight'

type Ctx = { canvasElement: HTMLElement }

const JITA_44 = 60003760
const KEEPSTAR = 1022167642188

export default {
    title: 'Features/Freight/FreightPopularRoutes',
    component: FreightPopularRoutes,
    parameters: {
        docs: {
            description: {
                component: [
                    'The "Popular routes" row at the foot of the checkout\'s Route card: the routes with the most finished contracts in the last 90 days (`GET /api/freight/popular-routes`), busiest first, at most four. Picking one loads `/partials/freight_route_component`, which fills in both From and To and re-quotes.',
                    'The quote partial re-renders the row out of band after every change, so the route between the picked stations is the pressed chip. The chip names the systems; its tooltip names the stations.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        routes: { control: 'object', description: '`FreightPopularRoute[]`, busiest first.' },
        from: { control: 'number', description: 'The picked From station.' },
        to: { control: 'number', description: 'The picked To station.' },
    },
    args: { routes: freight_popular_routes, from: JITA_44, to: KEEPSTAR },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const group = within(canvasElement).getByRole('group', { name: 'Popular routes' })
        const chips = within(group).getAllByRole('button')
        await expect(chips.map((chip) => chip.textContent?.trim())).toEqual(['Jita → Amamake', 'Amamake → Jita', 'Huola → Amamake', 'Jita → Auner'])
        await expect(chips.map((chip) => chip.getAttribute('aria-pressed'))).toEqual(['true', 'false', 'false', 'false'])
        // One press fills both ends.
        const url = chips[1].getAttribute('hx-get') ?? ''
        await expect(url).toContain(`from_location=${KEEPSTAR}`)
        await expect(url).toContain(`to_location=${JITA_44}`)
        await expect(chips[1]).toHaveAttribute('hx-target', '#freight-route-ends')
        await expect(chips[1]).toHaveAttribute('title', 'Amamake - Keepstar → Jita IV - Moon 4 - Caldari Navy Assembly Plant')
    },
}

export const OtherStationsPicked = {
    args: { to: 1 },
    play: async ({ canvasElement }: Ctx) => {
        const chips = within(canvasElement).getAllByRole('button')
        await expect(chips.every((chip) => chip.getAttribute('aria-pressed') === 'false')).toBe(true)
    },
}

export const NoRoutes = {
    args: { routes: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('group')).toBeNull()
        await expect(canvasElement.querySelector('#freight-popular-routes')).toBeInTheDocument()
    },
}
