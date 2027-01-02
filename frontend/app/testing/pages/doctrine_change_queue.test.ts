// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { change_by_assistant, change_pending_reviewer, fit_check_short } from '../../rust/fixtures/features/content'

const api = vi.hoisted(() => ({ list: vi.fn(), detail: vi.fn(), review: vi.fn(), editor: { value: true } }))
vi.mock('@helpers/api.minmatar.org/doctrine_changes', () => ({
    get_change_requests: api.list,
    get_change_request: api.detail,
    review_change_request: api.review,
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
}))
vi.mock('@helpers/doctrine_editor', async (original) => ({
    ...(await original<typeof import('@helpers/doctrine_editor')>()),
    can_edit_doctrines: async () => api.editor.value,
}))

import Queue from '@/pages/partials/doctrine_change_queue_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'rdy' }).encode()
const rows = [change_by_assistant, change_pending_reviewer]

async function render(query = '', form?: Record<string, string>) {
    const container = await AstroContainer.create()
    const headers = { cookie: `auth_token=${AUTH_TOKEN}`, 'hx-request': 'true' }
    const request = new Request(`http://localhost:4321/partials/doctrine_change_queue_component/${query}`, form
        ? { method: 'POST', body: new URLSearchParams(form), headers: { ...headers, 'content-type': 'application/x-www-form-urlencoded' } }
        : { headers })
    const response = await container.renderToResponse(Queue, { request })
    return { status: response.status, headers: response.headers, html: await response.text() }
}

/** The name of the row marked as open. */
const open_row = (html: string) => html.match(/<a[^>]*aria-current="true"[^>]*>\s*<span[^>]*>([^<]*)</)?.[1]

const toast = (headers: Headers) => JSON.parse(headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null

beforeEach(() => {
    api.editor.value = true
    api.list.mockReset().mockResolvedValue(rows)
    api.detail.mockReset().mockImplementation(async (_token: string, kind: string, id: number) =>
        ({ ...rows.find((row) => row.kind === kind && row.id === id), fit_check: fit_check_short }))
    api.review.mockReset().mockResolvedValue(change_by_assistant)
})

describe('doctrine review stream', () => {
    test('a pilot who can neither propose nor review is refused', async () => {
        api.editor.value = false
        expect((await render()).status).toBe(403)
        expect(api.list).not.toHaveBeenCalled()
    })

    test('the newest request opens first, with its fit check and who proposed it', async () => {
        const { html } = await render()
        expect(open_row(html)).toBe('Hurricane Fleet Issue')
        expect(html).toContain('Doesn’t fit at all skills V')
        expect(html).toContain('With an AI assistant')
    })

    test('a link opens the request it names, and one already decided opens the newest', async () => {
        expect(open_row((await render('?kind=fitting&id=31')).html)).toBe('Rifter Fleet Issue (Amamake)')
        expect(open_row((await render('?kind=doctrine&id=31')).html)).toBe('Hurricane Fleet Issue')
    })

    test('a decision opens the next request and the URL follows it', async () => {
        api.list.mockResolvedValue([change_pending_reviewer])
        const { html, headers } = await render('?kind=fitting&id=36', { action: 'approve', review_note: 'ok' })
        expect(api.review).toHaveBeenCalledWith(AUTH_TOKEN, 'fitting', 36, 'approve', 'ok')
        expect(toast(headers)).toEqual({ text: 'Change to Hurricane Fleet Issue approved' })
        expect(open_row(html)).toBe('Rifter Fleet Issue (Amamake)')
        expect(headers.get('HX-Replace-Url')).toBe('/ships/doctrines/review/?kind=fitting&id=31')
    })

    test('a refused decision keeps the request open and says why', async () => {
        api.review.mockRejectedValue(new Error('A fitting with that name already exists.', { cause: 409 }))
        const { html, headers } = await render('?kind=fitting&id=31', { action: 'approve', review_note: '' })
        expect(toast(headers)).toEqual({ text: "Your decision wasn't saved. A fitting with that name already exists.", tone: 'failed' })
        expect(open_row(html)).toBe('Rifter Fleet Issue (Amamake)')
        expect(headers.get('HX-Replace-Url')).toBeNull()
    })

    test('an empty queue says so', async () => {
        api.list.mockResolvedValue([])
        const { html } = await render()
        expect(html).toContain('No pending change requests.')
        expect(api.detail).not.toHaveBeenCalled()
    })
})
