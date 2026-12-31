// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partial reads auth_token from it.)
// Sending and withdrawing a tribe group's invites (#4198).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_group_invitations: vi.fn(),
    get_tribe_group: vi.fn(),
    send_group_invitations: vi.fn(),
    withdraw_group_invitation: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tribes')>()),
    ...api,
}))

import Invitations from '@/pages/partials/tribe_group_invitations_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'chief' }).encode()
const PARTIAL = 'http://localhost:4321/partials/tribe_group_invitations_component/?tribe_id=901&group_id=950'

const invite = (id: number, character_name: string, extra: Record<string, unknown> = {}) => ({
    id, character_name, character_id: 91000 + id, user_id: id, status: 'pending', dm_status: 'sent', dm_error: '',
    invited_by_name: 'Chief', note: '', created_at: '2026-12-30T10:00:00Z', expires_at: '2099-01-13T10:00:00Z', responded_at: null, ...extra,
})

async function call(method: string, { query = '', form, htmx = true }: { query?: string; form?: [string, string][]; htmx?: boolean } = {}) {
    const body = form && new FormData()
    form?.forEach(([key, value]) => body!.append(key, value))
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Invitations, {
        request: new Request(PARTIAL + query, {
            method,
            body,
            headers: {
                Cookie: `auth_token=${AUTH_TOKEN}`,
                'HX-Current-URL': 'http://localhost:4321/alliance/tribes/901/950/',
                ...(htmx ? { 'HX-Request': 'true' } : {}),
            },
        }),
    })
    return { status: response.status, headers: response.headers, events: JSON.parse(response.headers.get('HX-Trigger') ?? '{}'), html: await response.text() }
}

beforeEach(() => {
    vi.clearAllMocks()
    vi.spyOn(console, 'error').mockImplementation(() => {})
    api.get_tribe_group.mockResolvedValue({ id: 950, name: 'Dreads' })
    api.get_group_invitations.mockResolvedValue([invite(1, 'Doran Kett'), invite(2, 'Zoe Kari', { dm_status: 'skipped' })])
})

test('a send says how many were invited and refreshes the list of the group page', async () => {
    api.send_group_invitations.mockResolvedValue({ invitations: [invite(1, 'Doran Kett'), invite(2, 'Zoe Kari')], blocked: [] })
    const { events, headers, html } = await call('POST', { form: [['user_ids', '1'], ['user_ids', '2'], ['note', 'Hi']] })
    expect(api.send_group_invitations).toHaveBeenCalledWith(AUTH_TOKEN, 901, 950, [1, 2], 'Hi')
    expect(events['toast:show']).toMatchObject({ text: '2 invited', link: { label: 'View' } })
    expect(events['toast:show'].portraits).toHaveLength(2)
    expect(events['tribe-invites:sent']).toBe(true)
    expect(headers.get('HX-Retarget')).toBe('#tribe-group-invited')
    // The one whose DM wasn't delivered comes first.
    expect(html.indexOf('Zoe Kari')).toBeLessThan(html.indexOf('Doran Kett'))
    expect(html).toContain('DM not delivered')
})

test('a refused send names each pilot, and nothing is swapped or toasted', async () => {
    api.send_group_invitations.mockResolvedValue({ invitations: [], blocked: [{ user_id: 2, character_name: 'Zoe Kari', blocker: 'invited', membership_id: null, blocker_date: null }] })
    const { events, headers } = await call('POST', { form: [['user_ids', '1'], ['user_ids', '2']] })
    expect(events).toEqual({ 'tribe-invites:blocked': { 2: 'Already invited' } })
    expect(headers.get('HX-Reswap')).toBe('none')
})

test('a send that fails tells the pop-up', async () => {
    api.send_group_invitations.mockRejectedValue(new Error('down'))
    expect((await call('POST', { form: [['user_ids', '1']] })).events).toEqual({ 'tribe-invites:failed': {} })
})

test('withdrawing says whose invite, or that it failed', async () => {
    api.withdraw_group_invitation.mockResolvedValue(invite(1, 'Doran Kett', { status: 'withdrawn' }))
    expect((await call('DELETE', { query: '&invitation_id=1' })).events['toast:show'].text).toBe('Doran Kett’s invite withdrawn')
    api.withdraw_group_invitation.mockRejectedValue(new Error('answered'))
    expect((await call('DELETE', { query: '&invitation_id=1' })).events['toast:show']).toMatchObject({ tone: 'failed' })
})

test('an opened invite offers its link when the DM was not delivered', async () => {
    const { html } = await call('GET', { query: '&invitation_id=2' })
    expect(html).toContain('Copy invite link')
    expect((await call('GET', { query: '&invitation_id=1' })).html).not.toContain('Copy invite link')
    expect((await call('GET', { query: '&invitation_id=9' })).html).toContain('This invite is gone.')
})

test('a request that isn’t from the page changes nothing', async () => {
    expect((await call('POST', { form: [['user_ids', '1']], htmx: false })).status).toBe(403)
    expect(api.send_group_invitations).not.toHaveBeenCalled()
})
