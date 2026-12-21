// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
//
// The commanders roster lives on the Fleet Commanders group's Members tab, and
// the old Fleets › Commanders address redirects there (#3711).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Commanders from '@/pages/fleets/commanders.astro'
import FleetsHubTabs from '@components/blocks/FleetsHubTabs.astro'
import sitemap from '@json/sitemap.json'
import { clear_gates_cache } from '@helpers/gates'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'pilot', is_superuser: false }).encode()}`

let groups: Record<string, unknown[] | 'fail'> = {}
let tribes: unknown[] | 'fail' = []

beforeEach(() => {
    tribes = [{ id: 1 }, { id: 2 }]
    groups = {
        1: [{ id: 5, code: 'capitals.dreads' }],
        2: [{ id: 8, code: null }, { id: 9, code: 'pulse.fleet-commanders' }],
    }
    clear_gates_cache()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const answer = (value: unknown[] | 'fail' | undefined) =>
            value === 'fail' || value === undefined
                ? new Response(JSON.stringify({ detail: 'down' }), { status: 502 })
                : new Response(JSON.stringify(value))
        const tribe_id = path.match(/^\/api\/tribes\/(\d+)\/groups$/)?.[1]
        return answer(tribe_id ? groups[tribe_id] : path === '/api/tribes' ? tribes : undefined)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function open(cookie = AUTH) {
    const container = await AstroContainer.create()
    return container.renderToResponse(Commanders, {
        request: new Request('http://localhost:4321/fleets/commanders/', { headers: { cookie } }),
    })
}

describe('/fleets/commanders/', () => {
    test('redirects to the Members tab of the group, found by its code', async () => {
        const response = await open()
        expect(response.status).toBe(302)
        expect(response.headers.get('location')).toBe('/alliance/tribes/2/9/#members')
    })

    test('one tribe failing to load does not hide the group', async () => {
        groups[1] = 'fail'
        expect((await open()).headers.get('location')).toBe('/alliance/tribes/2/9/#members')
    })

    test('goes to the tribes when the group is not found', async () => {
        groups[2] = []
        expect((await open()).headers.get('location')).toBe('/alliance/tribes/')
        tribes = 'fail'
        expect((await open()).headers.get('location')).toBe('/alliance/tribes/')
    })

    test('asks a signed-out visitor to log in first', async () => {
        const location = (await open('')).headers.get('location') ?? ''
        expect(location).not.toContain('/alliance/tribes/')
    })
})

test('the Fleets hub has no Commanders tab', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(FleetsHubTabs, {
        props: { active: 'upcoming' },
        request: new Request('http://localhost:4321/fleets/upcoming/', { headers: { cookie: AUTH } }),
    })
    expect(html).toContain('/fleets/history/')
    expect(html).not.toContain('/fleets/commanders/')
})

test('the page finder no longer lists the old address', () => {
    expect(sitemap.map(({ path }) => path)).not.toContain('/fleets/commanders/')
})
