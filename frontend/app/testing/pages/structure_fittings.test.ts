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

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: null, user: null }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }),
}))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fittings: vi.fn(async () => FITS),
    get_fitting_by_id: vi.fn(async (id: number) => FITS.find(item => item.id === id)),
    get_fitting_skill_plan: vi.fn(async () => { throw new Error('No skill plan', { cause: 404 }) }),
}))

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

        expect(html).toContain('Structures have no pilot skill plan')
        expect(html).not.toContain('Check back once the fit is rated')
    })

    it('keeps the waiting message for a ship that is not rated yet', async () => {
        const html = await render(FittingView, '/partials/fitting_view_component/?fitting_id=2&view=skills')

        expect(html).toContain('Check back once the fit is rated')
        expect(html).not.toContain('Structures have no pilot skill plan')
    })
})
