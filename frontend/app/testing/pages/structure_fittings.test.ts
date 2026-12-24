// What a pilot sees for a structure fit (#3652): its render and service rack,
// a filter that finds it, and no pretend skill plan.
import { FORTIZAR, RIFTER, STRUCTURE_EFT } from '../helpers/structure_sde'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it, vi } from 'vitest'

const RIFTER_EFT = '[Rifter, Gate camp]\n[Empty Low slot]\n\n[Empty Med slot]\n\n200mm AutoCannon II'

const fit = (id: number, ship_id: number, name: string, eft_format: string) => ({
    id, ship_id, name, eft_format,
    description: '', minimum_pod: '', recommended_pod: '', tags: [],
    created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
    latest_version: '1', aliases: null, refits: [],
})
const FITS = [fit(1, FORTIZAR, 'Home staging', STRUCTURE_EFT), fit(2, RIFTER, '[FL33T] Gate camp', RIFTER_EFT)]

const request_user = vi.hoisted(() => ({ auth_token: null as string | null, user: null as object | null }))
vi.mock('@helpers/request_user', async (original) => ({
    ...(await original<typeof import('@helpers/request_user')>()),
    get_request_user: () => request_user,
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }),
}))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fittings: vi.fn(async () => FITS),
    get_fitting_by_id: vi.fn(async (id: number) => FITS.find(item => item.id === id)),
    get_fitting_check: vi.fn(async () => ({ checked: false, characters: [], swaps: [], missing_skills: [] })),
    get_fitting_supply: vi.fn(async () => [{ location_id: 1, name: 'Amamake', kind: 'home', for_sale: 0, lowest_price: null }]),
    get_fitting_pilots: vi.fn(async () => []),
    get_fitting_skill_plan: vi.fn(async () => { throw new Error('No skill plan', { cause: 404 }) }),
}))

vi.mock('@helpers/api.minmatar.org/fleets', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fleets')>()),
    get_fleet_composition: vi.fn(async () => []),
    get_my_fleet_fittings: vi.fn(async () => []),
    get_fleet_fitting_access: vi.fn(async () => ({ can_publish: false })),
}))

import { get_fittings } from '@helpers/api.minmatar.org/ships'
import AddShips from '../../src/pages/partials/fleet_add_ships_modal_component.astro'
import Finder from '../../src/pages/partials/fittings_finder_list_component.astro'
import FittingsPage from '../../src/pages/ships/fittings.astro'
import RenderPage from '../../src/pages/ships/fittings/render/[fitting_id].astro'
import FittingView from '../../src/pages/partials/fitting_view_component.astro'

async function render(page: Parameters<AstroContainer['renderToString']>[0], url: string, params = {}) {
    const container = await AstroContainer.create()
    return container.renderToString(page, { params, request: new Request(`http://localhost${url}`) })
}

describe('a structure fit on the site', () => {
    it('renders with its service rack and its own picture instead of a 3D model', async () => {
        const html = await render(RenderPage, '/ships/fittings/render/1/', { fitting_id: '1' })

        expect(html).toContain('data-slot="service"')
        expect(html).toContain(`types/${FORTIZAR}/render`)
        expect(html).not.toContain('bearcube')
        expect(html).not.toContain('<model-viewer')
    })

    it('is listed after the ships and can be filtered to', async () => {
        const html = await render(FittingsPage, '/ships/fittings/?ship_type=structures')

        expect(html).toMatch(/<option value="structures" selected[^>]*>\s*All structures/)
        expect(html).toContain('data-structure="true"')
        const heading = (type: string) => html.search(new RegExp(`<h2[^>]*>${type}</h2>`))
        expect(heading('Frigate')).toBeGreaterThan(-1)
        expect(heading('Citadel')).toBeGreaterThan(heading('Frigate'))
    })

    it('says a structure has no pilot skill plan', async () => {
        const html = await render(FittingView, '/partials/fitting_view_component/?fitting_id=1&view=skills')

        expect(html).toContain('Structures have no skill plan')
        expect(html).not.toContain('Check back once the fit is rated')
    })

    it('keeps the waiting message for a ship that is not rated yet', async () => {
        const html = await render(FittingView, '/partials/fitting_view_component/?fitting_id=2&view=skills')

        expect(html).toContain('Check back once the fit is rated')
        expect(html).not.toContain('Structures have no skill plan')
    })
})

describe('structure fits elsewhere on the site', () => {
    const only_ships = () => vi.mocked(get_fittings).mockResolvedValueOnce([FITS[1]] as never)

    it('offers no structures filter when there are none', async () => {
        only_ships()
        const html = await render(FittingsPage, '/ships/fittings/?ship_type=structures')

        expect(html).toContain('Gate camp')
        expect(html).not.toContain('value="structures"')
        expect(html).not.toContain('data-structure="true"')
    })

    it('marks only the structure group for the filter', async () => {
        const html = await render(FittingsPage, '/ships/fittings/')

        expect(html.match(/data-structure="true"/g)).toHaveLength(1)
        expect(html).not.toMatch(/<option value="structures" selected/)
    })

    it('shows the service group and keeps the empty slot in the copied EFT', async () => {
        const html = await render(FittingView, '/partials/fitting_view_component/?fitting_id=1')

        expect(html).toContain('Service Slots')
        expect(html).toContain('Standup Cloning Center I')
        expect(html).toContain('[Empty Service slot]')
    })

    it('gives a ship no service rack', async () => {
        const html = await render(RenderPage, '/ships/fittings/render/2/', { fitting_id: '2' })

        expect(html).not.toContain('data-slot="service"')
    })

    it('lists structures after ships in the finder', async () => {
        vi.mocked(get_fittings).mockResolvedValueOnce([FITS[0], { ...FITS[1], name: 'Home gate camp' }] as never)
        const html = await render(Finder, '/partials/fittings_finder_list_component?search=home')

        const ids = [...html.matchAll(/fitting-finder-data="(\d+)"/g)].map(match => match[1])
        expect(ids).toEqual(['2', '1'])
        expect(html).toContain('Citadel')
    })

    it('does not offer a structure when adding ships to a fleet', async () => {
        Object.assign(request_user, { auth_token: 'token', user: { user_id: 1, permissions: [] } })
        try {
            const html = await render(AddShips, '/partials/fleet_add_ships_modal_component/?fleet_id=1')

            expect(html).toContain('Gate camp')
            expect(html).not.toContain('Home staging')
            expect(html).not.toContain('Fortizar')
        } finally {
            Object.assign(request_user, { auth_token: null, user: null })
        }
    })
})

describe('the fitting page of a structure', () => {
    it('names the hull and shows its picture', async () => {
        const Page = (await import('../../src/pages/ships/fittings/normal/[fitting_id].astro')).default
        const container = await AstroContainer.create()
        const path = '/ships/fittings/normal/1-home-staging/'
        const html = await container.renderToString(Page, {
            params: { fitting_id: '1-home-staging' },
            request: new Request(`http://localhost${path}`),
        })

        expect(html).toContain(`types/${FORTIZAR}/render?size=512`)
        expect(html).toContain('alt="Fortizar"')
        expect(html).toContain('Standup Market Hub I')
        expect(html).not.toContain('<model-viewer')
    })

    it('has no check of skills, signed in or not', async () => {
        const Page = (await import('../../src/pages/ships/fittings/normal/[fitting_id].astro')).default
        const container = await AstroContainer.create()
        Object.assign(request_user, { auth_token: 'token', user: { user_id: 1 } })
        try {
            const html = await container.renderToString(Page, {
                params: { fitting_id: '1-home-staging' },
                request: new Request('http://localhost/ships/fittings/normal/1-home-staging/'),
            })

            for (const part of ['fitting-check', 'Buy it', 'Who flies it']) expect(html).not.toContain(part)
        } finally {
            Object.assign(request_user, { auth_token: null, user: null })
        }
    })
})
