// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// The /tasks/ subtitle counts the open rows the list shows, so it never says
// "Nothing open" above suggestions or team work up for grabs (#3424).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_my_tasks = vi.fn()
vi.mock('@helpers/api.minmatar.org/tasks', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tasks')>()),
    get_my_tasks: (...args: unknown[]) => get_my_tasks(...args),
    get_task_assignees: async () => ({ teams: [] }),
}))

import Page from '@/pages/tasks/index.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`

const task = (id: number, title: string) => ({
    id, title, body: '', kind: 'manual', weight: 'needs_you', status: 'open', when: '', due_date: null,
    opened_at: '2026-11-06T12:00:00Z', closed_at: null, close_note: '', snoozed_until: null,
    assignee: null, created_by: null, team_kind: '', team_id: null, team_role: '', team_label: '',
    link_url: '', link_label: '', project_id: null, project_name: '', stage: null, rule: '',
    recurrence: '', detail: '', waiting_on: '', comment_count: 0, thanked_by: [], still_needed: false,
    actions: [],
})

const board = (overrides: Record<string, unknown> = {}) => ({
    me: { user_id: 5, character_id: 2001, character_name: 'Rat Pilot' },
    paused: false, show_suggestions: true, can_assign: false, needs_you: 0, snoozed: 0,
    now: [], this_week: [], later: [], minute: [], up_for_grabs: [], closed_this_week: [], stopped: [],
    ...overrides,
})

beforeEach(() => {
    get_my_tasks.mockReset()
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

async function render() {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request('http://localhost/tasks/', { headers: { cookie: AUTH } }),
    })
    return response.text()
}

test('the subtitle counts team work up for grabs instead of saying nothing is open', async () => {
    get_my_tasks.mockResolvedValue(board({
        minute: [task(1, 'Answer a question')],
        up_for_grabs: [task(2, 'Review a fit'), task(3, 'Price a doctrine')],
    }))

    const html = await render()

    expect(html).toContain('3 open, none need you')
    expect(html).not.toContain('Nothing open')
})

test('the subtitle says one task is open when only one suggestion is listed', async () => {
    get_my_tasks.mockResolvedValue(board({ minute: [task(1, 'Answer a question')] }))

    const html = await render()

    expect(html).toContain('1 open, nothing needs you')
    expect(html).not.toContain('Nothing open')
})

test('the subtitle counts the tasks that need the pilot first', async () => {
    get_my_tasks.mockResolvedValue(board({
        needs_you: 2,
        now: [task(1, 'Fix your token')],
        this_week: [task(2, 'Read the brief')],
        up_for_grabs: [task(3, 'Review a fit')],
    }))

    const html = await render()

    expect(html).toContain('2 need you')
    expect(html).not.toContain('none need you')
})

test('an empty list has no subtitle: the empty state says it', async () => {
    get_my_tasks.mockResolvedValue(board())

    const html = await render()

    expect(html).not.toContain('Nothing open')
    expect(html).toContain('Nothing waiting on you.')
    expect(html).toContain('/images/sneak/coffee.webp')
})
