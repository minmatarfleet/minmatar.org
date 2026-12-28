// The fitting page shows the fit's EFT block as text: markup typed into a fit
// is shown, not run, for everyone who opens the public fitting page.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

const EFT = `[Rifter, <img src=x onerror=alert(1)>]
200mm AutoCannon II, EMP S`

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: null, user: null }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }),
}))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fitting_by_id: vi.fn(async () => ({
        id: 7,
        name: 'Rifter test',
        ship_id: 587,
        description: '',
        eft_format: EFT,
        minimum_pod: '',
        recommended_pod: '',
        tags: [],
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
        latest_version: '1',
        aliases: null,
        refits: [],
    })),
}))
vi.mock('@helpers/sde/ships', async (original) => ({
    ...(await original<typeof import('@helpers/sde/ships')>()),
    get_ship_info: vi.fn(async () => ({ type: 'Frigate' })),
}))
vi.mock('@helpers/fit_parser.ts', async (original) => ({
    ...(await original<typeof import('@helpers/fit_parser.ts')>()),
    parse_eft_for_render: vi.fn(async () => ({
        ship_name: 'Rifter', fitting_name: 'test', high_slots: [], med_slots: [],
        low_slots: [], rig_slots: [], subsystem_slots: [], drones: [], cargo: [],
    })),
    parse_pod: vi.fn(async () => []),
}))
vi.mock('@helpers/sde/items', async (original) => ({
    ...(await original<typeof import('@helpers/sde/items')>()),
    get_item_id: vi.fn(async () => 587),
}))

import FittingPage from '../../src/pages/ships/fittings/normal/[fitting_id].astro'

test('markup in a fit shows as text, not HTML', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(FittingPage, {
        params: { fitting_id: '7' },
        request: new Request('http://localhost/ships/fittings/normal/7-rifter-test/'),
    })

    expect(html).toContain('[Rifter, &lt;img src=x onerror=alert(1)&gt;]')
    expect(html).not.toContain('<img src=x onerror')
    expect(html).not.toContain('<img src="x" onerror')
})
