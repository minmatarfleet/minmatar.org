// @vitest-environment node
/** Active, Records and the partials they load: a corporation's leaders see their own corporations only (#4111). */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ get_corporation_applications: vi.fn(), get_alliance: vi.fn() }))
const access = vi.hoisted(() => ({ manage: false, led: [] as { corporation_id: number; name: string }[] }))

vi.mock('@helpers/api.minmatar.org/applications', async (original) => ({
    ...(await original<object>()),
    get_corporation_applications: api.get_corporation_applications,
}))
vi.mock('@helpers/fetching/corporations', async (original) => ({
    ...(await original<object>()),
    get_alliance_corporations_with_extraction: api.get_alliance,
}))
vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<object>()),
    get_users_character: vi.fn(async () => [{ user_id: 9, character_id: 90, character_name: 'Ilsa Sorn', corporation_id: 1, corporation_name: 'NPC Corp' }]),
}))
vi.mock('@helpers/gates', async (original) => {
    const gates = await original<typeof import('@helpers/gates')>()
    return {
        ...gates,
        get_gates: vi.fn(async () => ({
            ...gates.ANONYMOUS_GATES,
            user_id: 1,
            gate_source: 'features',
            features: access.manage ? ['applications.manage'] : [],
            led_corporations: access.led,
        })),
    }
})

import Active from '@/pages/alliance/corporations/applications.astro'
import Records from '@/pages/alliance/corporations/applications/records.astro'
import Links from '@/pages/alliance/corporations/applications/links.astro'
import List from '@/pages/partials/corporations_applications_component.astro'
import Item from '@/pages/partials/corporation_application_item_component.astro'

const token = new jose.UnsecuredJWT({ user_id: 1, username: 'lena' }).setIssuedAt().setExpirationTime('1h').encode()
// An associate corporation: never in the alliance's list.
const LED = { corporation_id: 98000009, name: 'Associate Corp' }
const ITEM = `/partials/corporation_application_item_component/?application_id=7&corporation=${encodeURIComponent(JSON.stringify({ id: LED.corporation_id, name: LED.name }))}`
const OPENED = [
    ['Active', Active, '/alliance/corporations/applications/'],
    ['Records', Records, '/alliance/corporations/applications/records/'],
    ['the list partial', List, '/partials/corporations_applications_component/'],
    ['the item partial', Item, ITEM],
] as const

async function load(component: any, url: string) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        partial: url.startsWith('/partials'),
        request: new Request(`http://localhost${url}`, { headers: { cookie: `auth_token=${token}` } }),
    })
}

const asked = () => api.get_corporation_applications.mock.calls.map(([, corporation_id]) => corporation_id)

beforeEach(() => {
    vi.clearAllMocks()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    access.manage = false
    access.led = []
    api.get_alliance.mockResolvedValue([
        { corporation_id: 98000001, corporation_name: 'Alliance Corp' },
        { corporation_id: 98000002, corporation_name: 'Other Corp' },
    ])
    api.get_corporation_applications.mockImplementation(async (_: string, corporation_id: number) => [
        { application_id: 7, user_id: 9, corporation_id, status: 'pending', created_at: null, updated_at: null },
        { application_id: 8, user_id: 9, corporation_id, status: 'accepted', created_at: null, updated_at: null },
    ])
})

describe('Active and Records', () => {
    it.each(OPENED)('%s refuses a pilot who leads nothing', async (_, component, url) => {
        expect((await load(component, url)).status).toBe(403)
        expect(api.get_corporation_applications).not.toHaveBeenCalled()
    })

    it.each(OPENED)('%s asks only for the corporations a leader leads', async (_, component, url) => {
        access.led = [LED]
        const response = await load(component, url)
        expect(response.status).toBe(200)
        expect(asked()).toEqual([LED.corporation_id])
        expect(await response.text()).toContain('Associate Corp')
    })

    it.each(OPENED)('%s shows application staff every corporation, and the associate they lead once', async (_, component, url) => {
        access.manage = true
        access.led = [LED, { corporation_id: 98000001, name: 'Alliance Corp' }]
        expect((await load(component, url)).status).toBe(200)
        expect(asked()).toEqual([98000001, 98000002, LED.corporation_id])
    })

    it('Links stays with application staff', async () => {
        access.led = [LED]
        expect((await load(Links, '/alliance/corporations/applications/links/')).status).toBe(403)
    })
})
