// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// The page a pilot applies on (#3815): who can answer, and what happens when
// the API doesn't.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import Page from '@/pages/alliance/corporations/[corporation]/apply.astro'
import Send from '@/pages/partials/corporation_application_send_component.astro'
import { APPLICATION_SENT_HEADER } from '@helpers/corporations/application_form'

const ID = 98000001
const PILOT = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}; primary_pilot=1`
const RULE = { id: 1, kind: 'skill_points', importance: 'required', text: '20M+ skill points on your main' }

let answers: Record<string, unknown>
let posted: string[]

beforeEach(() => {
    posted = []
    answers = {
        corporation: {
            corporation_id: ID, corporation_name: 'Rattini Tribe', active: true, type: 'alliance',
            introduction: '', biography: '', timezones: [], requirements: [],
        },
        requirements: { rules: [RULE], interview_topics: ['Sense of humor'] },
        mine: { checks: [{ ...RULE, rule_id: 1, status: 'met', detail: '84M skill points', ship_type_ids: [] }], can_apply: true, interview_topics: ['Sense of humor'] },
        application: { state: 'none' },
        profile_corporation: 1000,
    }
    for (const level of ['log', 'warn', 'error'] as const) vi.spyOn(console, level).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown) => body === undefined
            ? new Response(JSON.stringify({ detail: 'down' }), { status: 500 })
            : new Response(JSON.stringify(body), { status: 200 })
        if (init?.method === 'POST') { posted.push(path); return json({ id: 1 }) }
        if (path.endsWith('/gates')) return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        if (path.endsWith('/info')) return json(answers.corporation)
        if (path.endsWith(`/corporations/${ID}/mine`)) return json(answers.application)
        if (path.endsWith('/requirements/me')) return json(answers.mine)
        if (path.endsWith('/requirements')) return json(answers.requirements)
        if (path.includes('/profile')) return json({ user_id: 5, eve_character_profile: { character_id: 1, corporation_id: answers.profile_corporation } })
        return json({})
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

const PATH = 'http://localhost/alliance/corporations/rattini-tribe/apply/'
const open = async (cookie = '') => (await AstroContainer.create()).renderToResponse(Page, {
    params: { corporation: String(ID) },
    request: new Request(PATH, { headers: { cookie } }),
})
const read = async (response: Response) => {
    const html = await response.text()
    const main = html.slice(html.indexOf('data-layout="form"'))
    return main.slice(0, main.indexOf('</main>')).replace(/<(style|script)[\s\S]*?<\/\1>/g, '')
}

test('a pilot who meets the requirements can go on to the questions', async () => {
    const html = await read(await open(PILOT))
    expect(html).toContain('You can apply')
    expect(html).toContain('84M skill points')
    expect(html).toContain('Sense of humor')
    expect(html).toContain('x-on:click="go(2)"')
    expect(html).toContain('What drew you to Rattini Tribe?')
})

test('signed out: the requirements, and a way to sign in, without the questions', async () => {
    const html = await read(await open())
    expect(html).toContain('See if you can apply')
    expect(html).toContain('20M+ skill points on your main')
    expect(html).toContain('Sign in with your main character')
    expect(html).not.toContain('<form')
})

test('a member sees what applicants see, and has nothing to press', async () => {
    answers.profile_corporation = ID
    const html = await read(await open(PILOT))
    expect(html).toContain('See if you can apply')
    expect(html).toContain('20M+ skill points on your main')
    expect(html).not.toContain('go(2)')
    expect(html).not.toContain('<form')
})

test.each(['mine', 'requirements'])('when the %s do not load, it says so and never that they can apply', async (part) => {
    answers[part] = undefined
    const response = await open(PILOT)
    const html = await read(response)
    expect(response.status).toBe(200)
    expect(html).toContain("The requirements didn&#39;t load")
    expect(html).toContain('Try again')
    expect(html).not.toContain('You can apply')
    expect(html).not.toContain('<form')
})

test.each([
    ['is waiting for an answer', () => { answers.application = { state: 'open' } }],
    ['has applied elsewhere', () => { answers.application = { state: 'open_elsewhere' } }],
    ['finds the corporation closed', () => { answers.corporation = { ...answers.corporation as object, active: false } }],
])('a pilot who %s goes to the corporation page', async (_who, change) => {
    change()
    const response = await open(PILOT)
    expect(response.status).toBe(302)
    expect(response.headers.get('location')).toBe('/alliance/corporations/rattini-tribe/')
})

const send = async (cookie: string, body: Record<string, string>) => (await AstroContainer.create()).renderToResponse(Send, {
    partial: true,
    request: new Request(`http://localhost/partials/corporation_application_send_component/?corporation_id=${ID}`, {
        method: 'POST', headers: { cookie, 'HX-Request': 'true' }, body: new URLSearchParams(body),
    }),
})

test('sending while signed out redirects, but does not say it was sent', async () => {
    const response = await send('', {})
    expect(response.headers.get('HX-Redirect')).toContain('/redirects/auth_init')
    expect(response.headers.get(APPLICATION_SENT_HEADER)).toBeNull()
    expect(posted).toEqual([])
})

test('answers that are missing are refused before the API is asked', async () => {
    const response = await send(PILOT, { corp_app_introduction: '' })
    expect(response.headers.get('HX-Redirect')).toBeNull()
    expect((await response.text()).trim()).not.toBe('')
    expect(posted).toEqual([])
})

test('a sent application says so, and goes to the corporation page', async () => {
    const response = await send(PILOT, {
        corp_app_introduction: 'Hello', corp_app_timezone: 'EU', corp_app_user_timezone: 'Europe/London', corp_app_activity_region: 'EU', corp_app_activity_period: 'evening', corp_app_roles: 'fleet_damage',
        corp_app_agree_tenets: 'on', corp_app_confirm_auth_chars: 'on', corp_app_how_found: 'reddit_post_seen',
    })
    expect(await response.text()).toBe('')
    expect(response.headers.get(APPLICATION_SENT_HEADER)).toBe('1')
    expect(response.headers.get('HX-Redirect')).toBe('/alliance/corporations/rattini-tribe/')
    expect(posted).toHaveLength(1)
})
