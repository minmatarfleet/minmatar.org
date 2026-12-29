// @vitest-environment node
/** A corporation's page: its CEO and directors get a quiet link to Corporation applications (#4111). */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const access = vi.hoisted(() => ({ led: [] as { corporation_id: number; name: string }[] }))

vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<object>()),
    get_corporation_id_by_slug: vi.fn(async () => ({ corporation_id: 98000001 })),
    get_corporation_info: vi.fn(async () => ({ corporation_id: 98000001, corporation_name: 'Rattini Tribe', active: false, leadership: [], media: [] })),
    get_corporation_member_access: vi.fn(async () => null),
}))
vi.mock('@helpers/gates', async (original) => {
    const gates = await original<typeof import('@helpers/gates')>()
    return { ...gates, get_gates: vi.fn(async () => ({ ...gates.ANONYMOUS_GATES, user_id: 1, led_corporations: access.led })) }
})

import Page from '@/pages/alliance/corporations/[corporation]/index.astro'

const token = new jose.UnsecuredJWT({ user_id: 1, username: 'lena' }).setIssuedAt().setExpirationTime('1h').encode()
const LINK = /<a[^>]*href="\/alliance\/corporations\/applications\/"[^>]*>Corporation applications<\/a>/

async function load() {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        params: { corporation: 'rattini-tribe' },
        request: new Request('http://localhost/alliance/corporations/rattini-tribe/', { headers: { cookie: `auth_token=${token}` } }),
    })
    expect(response.status).toBe(200)
    return response.text()
}

beforeEach(() => {
    for (const level of ['log', 'warn', 'error'] as const) vi.spyOn(console, level).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

it('links to applications only for the people who lead this corporation', async () => {
    access.led = [{ corporation_id: 98000001, name: 'Rattini Tribe' }]
    expect(await load()).toMatch(LINK)

    access.led = [{ corporation_id: 98000002, name: 'Another Corp' }]
    expect(await load()).not.toMatch(LINK)
})
