// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// A closed survey shows as closed instead of a form that is refused on
// submit, and a refused save keeps what the pilot answered (#3453).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_survey_questions = vi.fn()
const submit_survey_response = vi.fn()
vi.mock('@helpers/api.minmatar.org/surveys', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/surveys')>()),
    get_survey_questions: (...args: unknown[]) => get_survey_questions(...args),
    get_survey_context: async () => CONTEXT,
    get_my_response: async () => ({ answers: { 'core.fleets': 'Yes' }, has_responded: true }),
    submit_survey_response: (...args: unknown[]) => submit_survey_response(...args),
}))

import Page from '@/pages/surveys/[id]/fill.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`

const CONTEXT = {
    character_id: 2001, character_name: 'Rat Pilot', corporation_id: 98000001, corporation_name: 'Rattini Tribe',
    ceo_id: null, ceo_name: '', corp_history: [], graduated: false, timezone: null, tribes: [], tribe_names: [],
    community_status: 'active', tenure_days: 30, tenure_cohort: '', joined_at: null, fleets_attended_quarter: 0,
    activity_tier: '', role_flags: [], guides_completed: 0, persona: '', tenure_note: '', fleets_note: '',
    guides_note: '', timezone_note: '',
}

const questions = (status?: string) => ({
    campaign_id: 3,
    definition_key: 'community',
    title: '2026 Q4 Community Survey',
    ...(status ? { status } : {}),
    member_blocks: [{
        key: 'core',
        title: 'Fleets',
        description: '',
        questions: [{
            key: 'core.fleets', type: 'single', label: 'Do you fly fleets?', help: '',
            choices: ['Yes', 'No'], rows: [], required: true, trendable: false,
        }],
    }],
})

beforeEach(() => {
    get_survey_questions.mockReset()
    submit_survey_response.mockReset()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(init: RequestInit = {}) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        params: { id: '3' },
        request: new Request('http://localhost/surveys/3/fill/', { ...init, headers: { cookie: AUTH, ...(init.headers ?? {}) } }),
    })
    return response.text()
}

const checked_choice = (html: string) =>
    [...html.matchAll(/<input[^>]*name="q__core\.fleets"[^>]*>/g)]
        .map((match) => match[0])
        .find((input) => /\schecked/.test(input))
        ?.match(/value="([^"]*)"/)?.[1]

test('a closed survey shows as closed, without the form', async () => {
    get_survey_questions.mockResolvedValue(questions('closed'))

    const html = await render()

    expect(html).toContain('This survey is closed')
    expect(html).not.toContain('name="q__core.fleets"')
})

test('an open survey shows the form', async () => {
    get_survey_questions.mockResolvedValue(questions('open'))

    const html = await render()

    expect(html).not.toContain('This survey is closed')
    expect(html).toContain('name="q__core.fleets"')
})

test('a refused save keeps the answers that were posted', async () => {
    get_survey_questions.mockResolvedValue(questions('open'))
    submit_survey_response.mockRejectedValue(new Error('This survey is not open for responses.', { cause: 400 }))

    const html = await render({
        method: 'POST',
        body: new URLSearchParams({ 'q__core.fleets': 'No' }),
        headers: { 'content-type': 'application/x-www-form-urlencoded' },
    })

    expect(html).toContain('This survey is not open for responses.')
    expect(checked_choice(html)).toBe('No')
})
