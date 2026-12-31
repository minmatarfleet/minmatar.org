// @vitest-environment node
/** Corporation applications > Recruits: who opens it, the corporation picker, the table and trying again (#4111). */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { recruits_for_leader, recruits_for_recruiter, recruits_with_long_names } from '../../rust/fixtures/features/recruits'

const api = vi.hoisted(() => ({ get_recruits: vi.fn() }))
const access = vi.hoisted(() => ({ manage: false, led: [] as { corporation_id: number; name: string }[] }))

vi.mock('@helpers/api.minmatar.org/applications', async (original) => ({
    ...(await original<object>()),
    get_recruits: api.get_recruits,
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

import Page from '@/pages/alliance/corporations/applications/recruits.astro'
import Partial from '@/pages/partials/recruits_component.astro'

const token = new jose.UnsecuredJWT({ user_id: 1, username: 'halla' }).setIssuedAt().setExpirationTime('1h').encode()
const ONE = { corporation_id: 98000001, name: 'Example Corp' }
const TWO = { corporation_id: 98000002, name: 'Example Corp Two' }
const PAGE = '/alliance/corporations/applications/recruits/'
const PARTIAL = '/partials/recruits_component/'

async function load(component: any, url: string, signed_in = true) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        partial: component === Partial,
        request: new Request(`http://localhost${url}`, { headers: signed_in ? { cookie: `auth_token=${token}` } : {} }),
    })
}

const tab_paths = (html: string) =>
    [...new Set([...html.matchAll(/href="\/alliance\/corporations\/applications\/([a-z]*)\/?"/g)].map((match) => match[1] || 'active'))].sort()

beforeEach(() => {
    vi.clearAllMocks()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    access.manage = false
    access.led = [ONE]
    api.get_recruits.mockResolvedValue(recruits_for_leader)
})

describe('who opens Recruits', () => {
    it('sends a signed-out visitor to sign in', async () => {
        const response = await load(Page, PAGE, false)
        expect(response.status).toBe(302)
        expect(api.get_recruits).not.toHaveBeenCalled()
    })

    it('refuses a pilot who neither leads a corporation nor reviews applications', async () => {
        access.led = []
        expect((await load(Page, PAGE)).status).toBe(403)
        expect((await load(Partial, PARTIAL)).status).toBe(403)
        expect(api.get_recruits).not.toHaveBeenCalled()
    })

    it('shows a leader without the staff permission every tab but Links', async () => {
        const response = await load(Page, PAGE)
        expect(response.status).toBe(200)
        expect(tab_paths(await response.text())).toEqual(['active', 'records', 'recruits'])
        // The API picks the list to open.
        expect(api.get_recruits.mock.lastCall).toEqual([token])
    })

    it('shows a recruiter all four tabs and only their own recruits', async () => {
        access.manage = true
        access.led = []
        api.get_recruits.mockResolvedValue(recruits_for_recruiter)
        const html = await (await load(Page, PAGE)).text()
        expect(tab_paths(html)).toEqual(['active', 'links', 'records', 'recruits'])
        expect(html).not.toContain('Recruited by')
        expect(html).not.toContain('name="corporation_id"')
        expect(api.get_recruits.mock.lastCall).toEqual([token])
    })

    it("passes on the API's 403", async () => {
        api.get_recruits.mockRejectedValue(new Error('no', { cause: 403 }))
        expect((await load(Page, PAGE)).status).toBe(403)
        expect((await load(Partial, `${PARTIAL}?corporation_id=5`)).status).toBe(403)
    })
})

/** The picker's options, and the one it opens on. */
function picker(html: string) {
    const options = [...html.matchAll(/<option value="([^"]*)"([^>]*)>([^<]*)</g)]
    return {
        names: options.map((option) => option[3]),
        shown: options.filter((option) => /\bselected\b/.test(option[2])).map((option) => option[3]),
    }
}

describe('the picker', () => {
    it('offers a leader who accepts applications their own accepts, last, and says which list is open', async () => {
        access.manage = true
        const on_corporation = picker(await (await load(Page, PAGE)).text())
        expect(on_corporation).toEqual({ names: ['Example Corp', 'Pilots you accepted'], shown: ['Example Corp'] })

        access.led = [ONE, TWO]
        api.get_recruits.mockResolvedValue(recruits_for_recruiter)
        const html = await (await load(Page, PAGE)).text()
        expect(picker(html)).toEqual({ names: ['Example Corp', 'Example Corp Two', 'Pilots you accepted'], shown: ['Pilots you accepted'] })
        expect(html).toContain("shown: 'mine'")
        expect(html).toMatch(/<select[^>]*aria-label="Whose recruits"/)
        expect(html).not.toContain('Recruited by')
    })

    it('opens on whichever corporation the API answered with', async () => {
        access.led = [ONE, TWO]
        api.get_recruits.mockResolvedValue({ ...recruits_for_leader, corporation_id: TWO.corporation_id })
        expect(picker(await (await load(Page, PAGE)).text()).shown).toEqual(['Example Corp Two'])
    })

    it('loads their own accepts when picked, and tries those again', async () => {
        access.manage = true
        api.get_recruits.mockResolvedValue({ ...recruits_for_recruiter, recruits: [] })
        expect(await (await load(Partial, `${PARTIAL}?corporation_id=mine`)).text()).toContain('No recruits yet')
        expect(api.get_recruits).toHaveBeenLastCalledWith(token, 'mine')

        api.get_recruits.mockRejectedValue(new Error('down'))
        expect(await (await load(Partial, `${PARTIAL}?corporation_id=mine`)).text()).toMatch(/recruits_component\/\?corporation_id=mine/)
    })

    it('tries the corporation it shows again when the page could not load a list', async () => {
        access.manage = true
        api.get_recruits.mockRejectedValue(new Error('down'))
        const html = await (await load(Page, PAGE)).text()
        expect(picker(html).shown).toEqual(['Example Corp'])
        expect(html).toMatch(new RegExp(`recruits_component/\\?corporation_id=${ONE.corporation_id}`))
    })

    it('is left out for someone who leads one corporation and does not accept applications', async () => {
        expect(await (await load(Page, PAGE)).text()).not.toContain('name="corporation_id"')
    })

    it('lists both corporations and loads the one picked', async () => {
        access.led = [ONE, TWO]
        const html = await (await load(Page, PAGE)).text()
        expect(html).toMatch(/<select[^>]*name="corporation_id"[^>]*hx-get="\/partials\/recruits_component\/"/)
        expect(html).toContain('>Example Corp Two</option>')

        const picked = await load(Partial, `${PARTIAL}?corporation_id=${TWO.corporation_id}`)
        expect(api.get_recruits).toHaveBeenLastCalledWith(token, TWO.corporation_id)
        expect(picked.headers.get('Cache-Control')).toBe('private, no-store')
        // The box comes back with the table, so the next pick still finds it.
        expect(await picked.text()).toContain('id="recruits"')
    })
})

describe('the table', () => {
    it('says who recruited each pilot, and when nobody is recorded', async () => {
        const html = await (await load(Partial, `${PARTIAL}?corporation_id=${ONE.corporation_id}`)).text()
        expect(html).toContain('Recruited by Tev Marrow')
        expect(html).toContain('>Not recorded<')
        expect(html).toContain('Recruiter not recorded')
        expect(html).toContain('Accepted in the last 6 months.')
    })

    it('greys only Left and the recruiter on a phone', async () => {
        const html = await (await load(Partial, PARTIAL)).text()
        const phone_lines = [...html.matchAll(/<small class="([^"]*recruit__phone[^"]*)"[^>]*>\s*([^<]*?)\s*<\/small>/g)]
        const greyed = (text: string) => phone_lines.filter((line) => line[2] === text).map((line) => line[1].includes('is-faded'))
        expect(greyed('Day 9 of trial')).toEqual([false])
        expect(greyed('Left')).toEqual([true])
        expect(new Set(greyed('Recruited by Halla Brenn'))).toEqual(new Set([true]))
    })

    it('offers Message only for a pilot with a Discord account to open', async () => {
        const html = await (await load(Partial, PARTIAL)).text()
        const messages = html.match(/href="https:\/\/discord\.com\/users\/\d+"/g) ?? []
        expect(messages).toHaveLength(recruits_for_leader.recruits.filter((recruit) => recruit.discord_id).length)
        expect(html).toContain('Message Ilsa Sorn on Discord')
        expect(html).not.toContain('Message Rusk Ulma on Discord')

        // A pilot with no main character can still be messaged.
        api.get_recruits.mockResolvedValue({ ...recruits_for_leader, recruits: recruits_with_long_names })
        const unnamed = await (await load(Partial, PARTIAL)).text()
        expect(unnamed).toContain('>Unknown character</span>')
        expect(unnamed).toContain('Message Unknown character on Discord')
    })

    it('says so when there are none', async () => {
        api.get_recruits.mockResolvedValue({ ...recruits_for_leader, recruits: [] })
        expect(await (await load(Partial, PARTIAL)).text()).toContain('No recruits yet')
    })

    it('tries the same corporation again when it could not be read, and keeps the box', async () => {
        api.get_recruits.mockRejectedValue(new Error('down'))
        const html = await (await load(Partial, `${PARTIAL}?corporation_id=${ONE.corporation_id}&delay=5`)).text()
        expect(html).toContain('id="recruits"')
        expect(html).toMatch(new RegExp(`recruits_component/\\?corporation_id=${ONE.corporation_id}&(amp;|#38;)?delay=`))
    })
})
