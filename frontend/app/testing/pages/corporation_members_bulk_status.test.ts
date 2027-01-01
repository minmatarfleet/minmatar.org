// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({ bulk: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/corporations', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/corporations')>()),
    set_corporation_member_status_bulk: api.bulk,
}))

import BulkPartial from '@/pages/partials/corporation_members_bulk_status_component.astro'
import BulkActions from '@components/blocks/CorporationMemberBulkActions.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'ceo' }).encode()
const BODY = { character_ids: '101,102', names: JSON.stringify(['Alpha', 'Bravo']) }

async function post(action: string, init: { method?: string, htmx?: boolean, body?: Record<string, string> } = {}) {
    const container = await AstroContainer.create()
    const headers: Record<string, string> = {
        cookie: `auth_token=${AUTH_TOKEN}`,
        'content-type': 'application/x-www-form-urlencoded',
    }
    if (init.htmx ?? true) headers['hx-request'] = 'true'
    const method = init.method ?? 'POST'
    const url = `http://localhost:4321/partials/corporation_members_bulk_status_component/?corporation_id=98000001&action=${action}`
    const body = method === 'POST' ? new URLSearchParams(init.body ?? BODY).toString() : undefined
    const response = await container.renderToResponse(BulkPartial, { request: new Request(url, { method, headers, body }) })
    return { status: response.status, html: await response.text(), toast: JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] }
}

beforeEach(() => {
    api.bulk.mockReset().mockResolvedValue({
        queued: 1,
        results: [
            { character_id: 101, outcome: 'queued', detail: null },
            { character_id: 102, outcome: 'skipped', detail: 'Already on leave' },
        ],
    })
})

describe('corp Members tab bulk status', () => {
    test('queues the picked members and names the ones that will not change', async () => {
        const { status, html, toast } = await post('leave')
        expect(status).toBe(200)
        expect(api.bulk).toHaveBeenCalledWith(AUTH_TOKEN, 98000001, 'leave', [101, 102])
        expect(toast).toEqual({ text: '1 member changing. Takes a minute' })
        expect(html).toContain('Refresh the list')
        expect(html).toMatch(/Bravo<\/strong>: Already on leave/)
        expect(html).not.toContain('Alpha')
    })

    test('sends more than 50 members in several requests and adds up the answers', async () => {
        api.bulk.mockImplementation(async (_token, _corporation, _action, ids: number[]) => ({
            queued: ids.length,
            results: ids.map((character_id) => ({ character_id, outcome: 'queued', detail: null })),
        }))
        const ids = Array.from({ length: 120 }, (_, i) => i + 1)
        const { toast } = await post('leave', { body: { character_ids: ids.join(','), names: JSON.stringify(ids.map(String)) } })
        expect(api.bulk.mock.calls.map((call) => call[3].length)).toEqual([50, 50, 20])
        expect(toast).toEqual({ text: '120 members changing. Takes a minute' })
    })

    test('says it could not confirm when the request fails', async () => {
        api.bulk.mockRejectedValue(new Error('Error changing community status'))
        const { html, toast } = await post('restore')
        expect(html).toContain('Refresh before trying again')
        expect(toast).toBeUndefined()
    })

    test('changes nothing without an htmx POST of a known action', async () => {
        expect((await post('leave', { method: 'GET' })).status).toBe(403)
        expect((await post('leave', { htmx: false })).status).toBe(403)
        expect((await post('alumni')).status).toBe(403)
        expect(api.bulk).not.toHaveBeenCalled()
    })

    test('offers only the buttons the viewer may use, each behind a confirm', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(BulkActions, {
            props: { post_url: '/partials/x/?corporation_id=1', export_url: '/members.csv?corporation_id=1', confirm_id: 'confirm', target: '#r', can_promote: true, can_leave: false, can_restore: true },
        })
        expect(html).toContain('action=promote')
        expect(html).toContain('action=restore')
        expect(html).not.toContain('action=leave')
        expect(html).toContain('Promote ~COUNT pilots?')
    })
})
