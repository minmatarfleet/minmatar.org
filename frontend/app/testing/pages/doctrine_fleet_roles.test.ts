// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { Window } from 'happy-dom'

const api = vi.hoisted(() => ({
    doctrine: vi.fn(), all: vi.fn(), board: vi.fn(), readiness: vi.fn(), editor: { value: true }, submit: vi.fn(), update: vi.fn(), admin: { value: false },
}))
vi.mock('@helpers/api.minmatar.org/doctrines', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/doctrines')>()),
    get_doctrine_by_id: api.doctrine,
    get_doctrines: api.all,
    get_doctrine_board: api.board,
    get_doctrine_readiness: api.readiness,
}))
vi.mock('@helpers/api.minmatar.org/locations', () => ({ get_locations_by_ids: async () => [] }))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fittings: async () => [FIT, LOGI, ACADEMY, DREAD, NAVY_DREAD],
}))
vi.mock('@helpers/api.minmatar.org/doctrine_changes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/doctrine_changes')>()),
    submit_doctrine_change: api.submit,
    get_change_requests: async () => [],
}))
vi.mock('@helpers/api.minmatar.org/fitting_admin', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fitting_admin')>()),
    update_doctrine: api.update,
}))
// The SDE snapshot isn't in the checkout.
vi.mock('@helpers/fetching/ships', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/ships')>()),
    get_fitting_item: async (fitting: any) => ({
        id: fitting.id, fitting_name: fitting.name, fitting_type: '', ship_type: 'Cruiser',
        ship_name: fitting.name, ship_id: fitting.ship_id, eft_format: '', tags: [],
    }),
}))
vi.mock('@helpers/sde/ships', async (original) => ({
    ...(await original<typeof import('@helpers/sde/ships')>()),
    get_ships_type: async (ids: number[]) => ids.map((ship_id) => ({ ship_id, type: [DREAD.ship_id, NAVY_DREAD.ship_id].includes(ship_id) ? 'Dreadnought' : 'Cruiser' })),
}))
vi.mock('@helpers/sde/items', async (original) => ({
    ...(await original<typeof import('@helpers/sde/items')>()),
    get_type_names: async () => new Map(),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ led_corporations: [] }),
    can: () => false,
}))
vi.mock('@helpers/doctrine_editor', async (original) => ({
    ...(await original<typeof import('@helpers/doctrine_editor')>()),
    can_admin_fittings: () => api.admin.value,
    can_edit_doctrines: () => api.editor.value,
}))

import DetailsPartial from '@/pages/partials/doctrine_details_component.astro'
import ChangeForm from '@/pages/partials/doctrine_change_form_component.astro'
import DoctrineList from '@/pages/ships/doctrines.astro'
import DoctrinesPartial from '@/pages/partials/doctrines_component.astro'
import DoctrinePage from '@/pages/ships/doctrines/[doctrine_id].astro'
import EditPage from '@/pages/ships/doctrines/edit/[doctrine_id].astro'

const FIT = { id: 11, name: 'Rifter', ship_id: 587, doctrine_role: 'damage', doctrine_role_set: false }
const LOGI = { id: 12, name: 'Scythe', ship_id: 631, doctrine_role: 'fleet-support', doctrine_role_set: true }
const DREAD = { id: 13, name: '[FL33T] Revelation', ship_id: 19720, doctrine_role: null, doctrine_role_set: false, capital_class: 'dread', capital_order: 'primary' }
const NAVY_DREAD = { ...DREAD, id: 14, name: '[FL33T] Revelation Navy Issue', ship_id: 73790, capital_order: null }
const ACADEMY = { id: 15, name: '[FL33T] Exequror', ship_id: 634, doctrine_role: 'remote-repair', doctrine_role_set: false }
const DOCTRINE = {
    id: 5, name: 'Rifters', type: 'non_strategic', description: 'Go fast.', created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z',
    primary_fittings: [FIT], secondary_fittings: [ACADEMY], support_fittings: [LOGI], utility_fittings: [], alts_fittings: [], capitals_fittings: [NAVY_DREAD, DREAD],
    sig_ids: [], location_ids: [], retired: false, navy_variant: false,
}
const OTHER = { ...DOCTRINE, id: 6, name: 'Napocs', type: 'strategic', location_ids: [1234567] }
const BOARD = { places: [
    { kind: 'deployed', name: 'Providence', doctrines: [{ doctrine_id: 6, ready: false }] },
    { kind: 'home', name: 'Amamake', doctrines: [{ doctrine_id: 5, ready: true }] },
] }
const READINESS = {
    academy: false, ready: false, ready_fitting_ids: [], away: [], to_name: 'Amamake', to_location_id: 1022,
    gap: { kind: 'skills', fitting_ids: [11], from_name: null, on_contract: false, owns_other: false, days: 3 },
}
const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'rdy' }).encode()

async function render(partial: any, path: string, { form, signed_in = true }: { form?: Record<string, string | string[]>, signed_in?: boolean } = {}) {
    const container = await AstroContainer.create()
    const headers = { ...(signed_in ? { cookie: `auth_token=${AUTH_TOKEN}` } : {}), 'hx-request': 'true' }
    const init = form
        ? { method: 'POST', body: new URLSearchParams(Object.entries(form).flatMap(([key, value]) => [value].flat().map((one) => [key, one]))), headers: { ...headers, 'content-type': 'application/x-www-form-urlencoded' } }
        : { headers }
    const response = await container.renderToResponse(partial, { request: new Request(`http://localhost:4321/partials/${path}`, init) })
    return { status: response.status, html: await response.text() }
}

beforeEach(() => {
    api.admin.value = false
    api.doctrine.mockReset().mockResolvedValue(DOCTRINE)
    api.editor.value = true
    api.all.mockReset().mockResolvedValue([DOCTRINE, OTHER])
    api.board.mockReset().mockResolvedValue(BOARD)
    api.readiness.mockReset().mockResolvedValue(READINESS)
    api.submit.mockReset().mockResolvedValue({})
    api.update.mockReset().mockResolvedValue({})
})

async function page(component: any, path: string, { params = {}, signed_in = true } = {}) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(component, {
        params,
        request: new Request(`http://localhost:4321${path}`, { headers: signed_in ? { cookie: `auth_token=${AUTH_TOKEN}` } : {} }),
    })
    const { document } = new Window()
    const html = await response.text()
    document.body.innerHTML = html
    return { status: response.status, headers: response.headers, html, document }
}

const text = (document: any, selector: string) => [...document.querySelectorAll(selector)].map((found: any) => found.textContent.trim().replace(/\s+/g, ' '))

describe('the doctrine page body', () => {
    const PATH = 'doctrine_details_component/?doctrine_id=5'

    test('ships are under their role with what the viewer is missing', async () => {
        const { html } = await render(DetailsPartial, PATH)
        expect(html).toMatch(/Damage\s*<a[^>]*\/guides\/damage-guide/)
        expect(html).toContain('Your Rifter is closest, with 3 days of training left.')
        expect(html).toContain('View skill plan')
        // The Academy's ship is grey for a member; nothing is labelled Primary or SRP.
        expect(html.match(/doctrine-ship--faded[" ]/g)).toHaveLength(1)
        expect(html).not.toMatch(/>\s*(Primary|SRP)\s*</)
        // The dread to bring first is before the other one.
        expect(html.indexOf('>[FL33T] Revelation<')).toBeLessThan(html.indexOf('>[FL33T] Revelation Navy Issue<'))
    })

    test('a ready ship is marked and nothing is said to be missing', async () => {
        api.readiness.mockResolvedValue({ ...READINESS, ready: true, ready_fitting_ids: [11], gap: null })
        const { html } = await render(DetailsPartial, PATH)
        expect(html.match(/doctrine-state--ready[" ]/g)).toHaveLength(1)
        expect(html).not.toContain('doctrine-gap')
    })

    test('an academy pilot sees their own ship in color', async () => {
        api.readiness.mockResolvedValue({ ...READINESS, academy: true })
        const { html } = await render(DetailsPartial, PATH)
        expect(html).not.toMatch(/doctrine-ship--faded[" ]/)
        expect(html).not.toContain('show_confirm_dialog')
    })

    test('when the readiness check fails the ships still show', async () => {
        api.readiness.mockRejectedValue(new Error('timed out'))
        const { status, html } = await render(DetailsPartial, PATH)
        expect(status).toBe(200)
        expect(html).toContain('>Rifter<')
        expect(html).not.toContain('doctrine-gap')
    })

    test("signed out, nobody's readiness is asked for", async () => {
        const { html } = await render(DetailsPartial, PATH, { signed_in: false })
        expect(api.readiness).not.toHaveBeenCalled()
        expect(html).toContain('>Rifter<')
    })
})

describe('the doctrine page', () => {
    const open = (options = {}) => page(DoctrinePage, '/ships/doctrines/5-rifters/', { params: { doctrine_id: '5-rifters' }, ...options })

    test('ends with the row of doctrines by place, the open one marked', async () => {
        const { status, document, html } = await open()
        expect(status).toBe(200)
        expect(text(document, '.doctrine-switcher p')).toEqual(['Providence', 'Amamake'])
        expect(text(document, '.doctrine-switcher [aria-current]')).toEqual(['Rifters'])
        expect(html).not.toContain('Recent fleets')
    })

    test('one flown from two places is in the row once, under the deployment', async () => {
        api.board.mockResolvedValue({ places: [BOARD.places[0], { ...BOARD.places[1], doctrines: [{ doctrine_id: 5, ready: true }, { doctrine_id: 6, ready: false }] }] })
        const { document } = await open()
        expect(text(document, '.doctrine-switcher a')).toEqual(['Napocs', 'Rifters'])
    })

    test('only a doctrine editor gets the edit link', async () => {
        expect((await open()).html).toContain('/ships/doctrines/edit/5/')
        api.editor.value = false
        expect((await open()).html).not.toContain('/ships/doctrines/edit/5/')
    })

    test('without the other doctrines the page still shows its ships', async () => {
        api.all.mockRejectedValue(new Error('down'))
        const { status, document, html } = await open()
        expect(status).toBe(200)
        expect(html).toContain('>Rifter<')
        expect(document.querySelector('.doctrine-switcher')).toBeNull()
    })
})

describe('the doctrine list', () => {
    const TABS = '.page-heading .section-tab'
    const BOTH = { places: [BOARD.places[0], { ...BOARD.places[1], doctrines: [{ doctrine_id: 5, ready: true }, { doctrine_id: 6, ready: false }] }] }

    test('opens on the deployment, with a tab for each place and no search', async () => {
        const { document } = await page(DoctrineList, '/ships/doctrines/')
        expect(text(document, TABS)).toEqual(['Providence', 'Amamake'])
        expect(text(document, `${TABS}[aria-current]`)).toEqual(['Providence'])
        expect(text(document, '.doctrine-tile h2')).toEqual(['Napocs'])
        expect(text(document, '.doctrine-tile .doctrine-state')).toEqual(['Not ready'])
        expect(document.querySelector('.page-layout input')).toBeNull()
    })

    test("the address opens home, where a doctrine flown from both is too, without a number", async () => {
        api.board.mockResolvedValue(BOTH)
        api.all.mockResolvedValue([DOCTRINE, { ...OTHER, location_ids: [1234567, 1022] }])
        const home = [...(await page(DoctrineList, '/ships/doctrines/')).document.querySelectorAll(TABS)].at(-1)?.getAttribute('href')
        expect(home).toBe('/ships/doctrines/?tab=home')
        const { document } = await page(DoctrineList, home!)
        expect(text(document, `${TABS}[aria-current]`)).toEqual(['Amamake'])
        expect(text(document, '.doctrine-tile h2')).toEqual(['Napocs', 'Rifters'])
    })

    test('nothing deployed: the cards without tabs, whatever the address asks for', async () => {
        api.board.mockResolvedValue({ places: [{ kind: 'home', name: 'Amamake', doctrines: [{ doctrine_id: 5, ready: true }, { doctrine_id: 6, ready: false }] }] })
        const { document } = await page(DoctrineList, '/ships/doctrines/?tab=deployed')
        expect(document.querySelector(TABS)).toBeNull()
        expect(text(document, '.doctrine-tile h2')).toEqual(['Napocs', 'Rifters'])
    })

    test('after an error the same tab loads, with the tabs the page could not draw', async () => {
        api.all.mockRejectedValueOnce(new Error('down'))
        const failed = await page(DoctrineList, '/ships/doctrines/?tab=home')
        const retry = failed.document.querySelector('[hx-get*="doctrines_component"]')!.getAttribute('hx-get')!
        expect(retry).toContain('tab=home')
        api.all.mockRejectedValueOnce(new Error('down'))
        expect((await page(DoctrinesPartial, retry)).document.querySelector('[hx-get]')?.getAttribute('hx-get')).toContain('tab=home')
        const { document } = await page(DoctrinesPartial, retry)
        expect(text(document, '.section-tab')).toEqual(['Providence', 'Amamake'])
        expect(text(document, '.section-tab[aria-current]')).toEqual(['Amamake'])
        expect(text(document, '.doctrine-tile h2')).toEqual(['Rifters'])
    })

    test("the doctrines are asked for as the viewer, so a member gets the places only they may see", async () => {
        await page(DoctrineList, '/ships/doctrines/')
        expect(api.all).toHaveBeenLastCalledWith(AUTH_TOKEN)
        await page(DoctrineList, '/ships/doctrines/', { signed_in: false })
        expect(api.all.mock.lastCall?.[0]).toBeFalsy()
    })

    test('an old link to a location opens the first tab', async () => {
        const { status, document } = await page(DoctrineList, '/ships/doctrines/?location_id=1234567')
        expect(status).toBe(200)
        expect(text(document, '.doctrine-tile h2')).toEqual(['Napocs'])
    })

    test("signed out, a hidden deployment is neither named nor given away by its location, and there is no state", async () => {
        api.board.mockResolvedValue({ places: [
            { kind: 'deployed', name: null, doctrines: [{ doctrine_id: 6, ready: null }] },
            { kind: 'home', name: 'Amamake', doctrines: [{ doctrine_id: 5, ready: null }] },
        ] })
        const { document, html } = await page(DoctrineList, '/ships/doctrines/', { signed_in: false })
        expect(text(document, TABS)).toEqual(['Deployed', 'Amamake'])
        expect(html).not.toContain('1234567')
        expect(document.querySelector('.doctrine-state')).toBeNull()
    })

    test('a stale session still gets the places, and no answer at all still gets the doctrines', async () => {
        api.board.mockImplementation(async (token?: string) => {
            if (token) throw new Error('401')
            return BOARD
        })
        expect(text((await page(DoctrineList, '/ships/doctrines/')).document, TABS)).toEqual(['Providence', 'Amamake'])
        api.board.mockRejectedValue(new Error('down'))
        const { document } = await page(DoctrineList, '/ships/doctrines/')
        expect(document.querySelector(TABS)).toBeNull()
        expect(text(document, '.doctrine-tile h2')).toEqual(['Napocs', 'Rifters'])
    })
})

describe("the doctrine editor's headings", () => {
    const FORM = { name: 'Rifters', type: 'non_strategic', description: 'Go fast.', primary: '11', support: '12', page_roles: 'true' }
    const path = (intent: string) => `doctrine_change_form_component/?doctrine_id=5&intent=${intent}`

    test('a chosen heading is listed in the review and an unchanged one is not', async () => {
        const { html } = await render(ChangeForm, path('review'), { form: { ...FORM, page_role_11: 'fleet-disruption', page_role_12: 'fleet-support' } })
        expect(html).toContain('Shown under Fleet Disruption')
        expect(html).not.toContain('Shown under Fleet Support')
        expect(html).not.toContain('Heading set by its modules')
    })

    test('clearing a chosen heading hands it back to the modules', async () => {
        const { html } = await render(ChangeForm, path('review'), { form: { ...FORM, page_role_12: '' } })
        expect(html).toContain('Heading set by its modules')
        await render(ChangeForm, path('submit'), { form: { ...FORM, page_role_12: '' } })
        expect(api.submit).toHaveBeenLastCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ fleet_roles: {}, preview: false }))
    })

    test('an unknown heading is dropped, and an older page leaves the headings alone', async () => {
        await render(ChangeForm, path('submit'), { form: { ...FORM, page_role_11: 'captain', page_role_12: 'remote-repair' } })
        expect(api.submit.mock.calls[0][2].fleet_roles).toEqual({ 12: 'remote-repair' })
        const { page_roles: _, ...older } = FORM
        await render(ChangeForm, path('submit'), { form: older })
        expect(api.submit.mock.calls[1][2]).not.toHaveProperty('fleet_roles')
    })

    test("a fitting admin's direct save carries the headings", async () => {
        api.admin.value = true
        await render(ChangeForm, path('apply_now'), { form: { ...FORM, page_role_11: 'tackle', page_role_12: 'remote-repair' } })
        expect(api.update).toHaveBeenCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ fleet_roles: { 12: 'remote-repair' } }))
    })
})

describe("the doctrine editor's capital order", () => {
    const FORM = {
        name: 'Rifters', type: 'non_strategic', description: 'Go fast.', primary: '11', secondary: '15', support: '12', capitals: ['13', '14'],
        page_roles: 'true', page_role_12: 'fleet-support',
    }
    const path = (intent: string) => `doctrine_change_form_component/?doctrine_id=5&intent=${intent}`

    test('a swap is listed in the review and sent', async () => {
        const form = { ...FORM, capital_order_13: 'secondary', capital_order_14: 'primary' }
        const { html } = await render(ChangeForm, path('review'), { form })
        expect(html).toContain('Now Primary')
        expect(html).toContain('Now Secondary')
        await render(ChangeForm, path('submit'), { form })
        expect(api.submit).toHaveBeenLastCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ capital_order: { 13: 'secondary', 14: 'primary' } }))
    })

    test("an unchanged order isn't a change, no order clears it, and nonsense is dropped", async () => {
        const kept = await render(ChangeForm, path('review'), { form: { ...FORM, capital_order_13: 'primary', capital_order_14: '' } })
        expect(kept.html).not.toMatch(/Now (Primary|Secondary)|No order now/)
        const cleared = await render(ChangeForm, path('review'), { form: { ...FORM, capital_order_13: '', capital_order_14: 'last' } })
        expect(cleared.html.match(/No order now/g)).toHaveLength(1)
        expect(api.submit.mock.lastCall?.[2].capital_order).toEqual({})
    })

    test('a direct save carries the order, and an older page leaves it alone', async () => {
        api.admin.value = true
        await render(ChangeForm, path('apply_now'), { form: { ...FORM, capital_order_14: 'primary' } })
        expect(api.update).toHaveBeenCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ capital_order: { 14: 'primary' } }))
        const { page_roles: _, ...older } = FORM
        await render(ChangeForm, path('submit'), { form: older })
        expect(api.submit.mock.lastCall?.[2]).not.toHaveProperty('capital_order')
    })
})

describe('the doctrine editor page', () => {
    async function editor() {
        const container = await AstroContainer.create()
        const response = await container.renderToResponse(EditPage, {
            params: { doctrine_id: '5' },
            request: new Request('http://localhost:4321/ships/doctrines/edit/5/', { headers: { cookie: `auth_token=${AUTH_TOKEN}` } }),
        })
        const { document } = new Window()
        document.body.innerHTML = await response.text()
        const form = document.querySelector('#doctrine-form')!
        // The form's own Alpine state, without a browser.
        return { form, state: new Function(`return (${form.getAttribute('x-data')})`)() }
    }

    test("the capitals have a list per class, and the core list isn't called Primary", async () => {
        const { form } = await editor()
        const titles = [...form.querySelectorAll('h3')].map((title) => title.textContent?.trim().replace(/\s+/g, ' '))
        expect(titles).toEqual(['Core 1', 'Academy 1 L3ARN pilots only', 'Support 1', 'Utility 0', 'Dreads 2', 'Carriers 0', 'FAX 0', 'Capitals 0', 'Alts 0'])
    })

    test('making a dread Primary moves the old one to Secondary, and both count as changes', async () => {
        const { state } = await editor()
        expect(state.change_count()).toBe(0)
        state.set_order(14, 'primary')
        expect(state.orders).toEqual({ 13: 'secondary', 14: 'primary' })
        expect(state.change_count()).toBe(2)
        state.discard()
        expect(state.change_count()).toBe(0)
        // Out of the capitals, its order goes with it: one change, not two.
        state.set_order(13, '')
        state.set_role('capitals', 13, 'alts')
        expect(state.change_count()).toBe(1)
        expect(state.section_count('capitals', 'dread')).toBe(1)
        expect(state.is_empty('capitals', 'carrier')).toBe(true)
    })
})

describe("the doctrine editor's Navy and Open ships", () => {
    const both = ['navy', 'open']
    const VARIANTS = {
        ...DOCTRINE,
        navy_variant: true,
        staging_variants: [],
        primary_fittings: [{ ...FIT, variants: both }],
        secondary_fittings: [],
        support_fittings: [{ ...LOGI, variants: ['open'] }, { ...ACADEMY, variants: ['navy'] }],
        capitals_fittings: [],
    }
    const FORM = {
        name: 'Rifters', type: 'non_strategic', description: 'Go fast.', page_roles: 'true', navy_variant: 'true', navy_ships: 'true',
        primary: '11', support: '12', page_role_12: 'fleet-support',
        navy_primary: '11', navy_support: '15',
    }
    const path = (intent: string) => `doctrine_change_form_component/?doctrine_id=5&intent=${intent}`
    const review = async (form: Record<string, string | string[]>) => {
        const { html } = await render(ChangeForm, path('review'), { form })
        const { document } = new Window()
        document.body.innerHTML = html
        return text(document, '.doctrine-review__row')
    }

    test('unchanged lists have nothing to review', async () => {
        api.doctrine.mockResolvedValue(VARIANTS)
        expect(await review(FORM)).toEqual([])
    })

    test('a ship that leaves one variant says which, and the other keeps it', async () => {
        api.doctrine.mockResolvedValue(VARIANTS)
        expect(await review({ ...FORM, navy_primary: [] })).toEqual(['Rifter Navy: Removed from Core'])
        expect(await review({ ...FORM, primary: [], utility: '11' })).toEqual(['Rifter Open: Moved to Utility'])
    })

    test('turning Navy off lists each Navy ship that goes, and no Open one', async () => {
        api.doctrine.mockResolvedValue(VARIANTS)
        expect(await review({ ...FORM, navy_variant: 'false' })).toEqual([
            'Navy variant Removed', 'Rifter Navy: Removed from Core', '[FL33T] Exequror Navy: Removed from Support',
        ])
    })

    test('turning Navy on lists the ships it starts with', async () => {
        const form = { ...FORM, secondary: '15', capitals: ['13', '14'], capital_order_13: 'primary', navy_support: [] }
        expect(await review(form)).toEqual(['Navy variant Added', 'Rifter Navy: Added to Core'])
    })

    test('without a Navy variant no change names one', async () => {
        const form = { ...FORM, navy_variant: 'false', navy_ships: 'false', secondary: '15', capitals: ['13', '14'], capital_order_13: 'primary', primary: [] }
        expect(await review(form)).toEqual(['Rifter Removed from Core'])
    })

    test('both lists are sent, for review and by a fitting admin', async () => {
        const navy_composition = expect.objectContaining({ primary: [11], support: [15] })
        const composition = expect.objectContaining({ primary: [11], support: [12] })
        await render(ChangeForm, path('submit'), { form: FORM })
        expect(api.submit).toHaveBeenLastCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ composition, navy_composition, navy_fleet_roles: {} }))
        api.admin.value = true
        await render(ChangeForm, path('apply_now'), { form: FORM })
        expect(api.update).toHaveBeenLastCalledWith(AUTH_TOKEN, 5, expect.objectContaining({ composition, navy_composition, navy_fleet_roles: {} }))
    })
})
