// In production the proxy doesn't tell the site its https address, so Astro.url says http://localhost:4321.
// Anything a pilot copies or a crawler reads must still name the public site, and requests stay relative.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'

vi.mock('@helpers/env', async (original) => ({
    ...(await original<object>()),
    is_prod_mode: () => true,
    get_prod_url: () => 'https://my.minmatar.org',
    get_friend_auth_url: () => 'https://api.minmatar.org/friend',
}))

import CombatLogItem from '@components/blocks/CombatLogItem.astro'
import DeliveryContract from '@components/blocks/DeliveryContract.astro'
import ErrorRefetch from '@components/blocks/ErrorRefetch.astro'
import PhoneMenu from '@components/blocks/PhoneMenu.astro'
import UserAuth from '@components/UserAuth.astro'
import { ANONYMOUS_GATES } from '@helpers/gates'
import { public_url } from '@helpers/seo'
import PostPage from '@/pages/alliance/propaganda/[post_id].astro'
import WelcomePage from '@/pages/friend/welcome.astro'

const POST = {
    post_id: 399,
    title: 'Crawl post',
    slug: 'crawl-post',
    date_posted: '2026-12-01T10:00:00Z',
    user_id: 7,
    state: 'published',
    tag_ids: [1],
    seo_description: 'Excerpt',
    content: 'Body',
    author_character_id: 1,
    author_character_name: 'Author',
    members_only: false,
    host_group: null,
    tribe_group_ids: [],
}

beforeEach(() => {
    for (const method of ['log', 'warn', 'error'] as const) vi.spyOn(console, method).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = String(input)
        const json = (body: unknown) => new Response(JSON.stringify(body))
        if (path.includes('/api/blog/posts/399')) return json(POST)
        if (path.includes('/api/users/me/gates'))
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        return json([])
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, path: string, options: object = {}) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(component, {
        request: new Request(`http://localhost:4321${path}`),
        ...options,
    })
    return new DOMParser().parseFromString(html, 'text/html')
}

describe('the address of the site behind its proxy', () => {
    test('a page keeps its path and query on the public address', () => {
        expect(public_url(new URL('http://localhost:4321/fleets/?tab=x')).href).toBe('https://my.minmatar.org/fleets/?tab=x')
    })

    // A post is shared from its title, with the address the browser shows (#3979).
    test('a post never names the internal address', async () => {
        const doc = await render(PostPage, '/alliance/propaganda/crawl-post-399/', { params: { post_id: 'crawl-post-399' } })

        expect(doc.querySelector('.page-share__button')).not.toBeNull()
        expect(doc.documentElement.innerHTML).not.toContain('localhost:4321')
    })

    test('the welcome page for guests names the public site in its link preview', async () => {
        const doc = await render(WelcomePage, '/friend/welcome')
        const meta = (name: string) => doc.querySelector(`meta[property="${name}"]`)?.getAttribute('content')

        expect(meta('og:url')).toBe('https://my.minmatar.org/friend/welcome')
        expect(meta('og:image')).toBe('https://my.minmatar.org/images/link-previews/home.jpg')
    })

    test('the invoice link of an order names the public site', async () => {
        const doc = await render(DeliveryContract, '/industry/orders/1/', {
            props: {
                order: { id: 1, character: {}, location: {} },
                item: { id: 2, eve_type_id: 587, eve_type_name: 'Rifter', quantity: 1 },
                assignment: { id: 3, quantity: 1, character: { character_id: 1, character_name: 'Pilot' } },
            },
        })

        expect(doc.body.innerHTML).toContain("invoice_url: 'https://my.minmatar.org/invoice/")
    })

    test('the link to share a combat log names the public site', async () => {
        const doc = await render(CombatLogItem, '/intel/combatlog/', {
            props: { log: { id: 5, fleet_id: 0, fitting_id: 0, created_at: '2026-12-01T10:00:00Z', system_name: 'Amamake' } },
        })

        expect(doc.body.innerHTML).toContain('https://my.minmatar.org/intel/combatlog/5')
    })

    test('the menu sign-in link brings a signed-out pilot back to this page on the public site', async () => {
        const doc = await render(UserAuth, '/legal/terms/')
        const href = [...doc.querySelectorAll('a[href]')]
            .map((a) => a.getAttribute('href') ?? '')
            .find((h) => h.includes('/redirects/auth_init'))

        expect(href).toBeDefined()
        expect(new URL(href!, 'https://my.minmatar.org').searchParams.get('redirect_url')).toBe('https://my.minmatar.org/legal/terms/')
        expect(doc.body.innerHTML).not.toContain('localhost')
    })

    test('the phone menu sign-in button names the public site', async () => {
        const doc = await render(PhoneMenu, '/legal/privacy/', {
            props: { authenticated: false, gates: ANONYMOUS_GATES },
        })
        const href = [...doc.querySelectorAll('a[href]')]
            .map((a) => a.getAttribute('href') ?? '')
            .find((h) => h.includes('/redirects/auth_init'))

        expect(href).toBeDefined()
        expect(new URL(href!, 'https://my.minmatar.org').searchParams.get('redirect_url')).toBe('https://my.minmatar.org/legal/privacy/')
    })

    test('a retry asks this site again, whatever its address', async () => {
        const doc = await render(ErrorRefetch, '/fleets/', {
            props: { args: { partial: 'http://localhost:4321/partials/fleet_invites_component?id=1', error: { message: 'x' }, delay: 0 } },
        })

        expect(doc.querySelector('[hx-get]')?.getAttribute('hx-get')).toMatch(/^\/partials\/fleet_invites_component\?id=1&delay=/)
    })
})
