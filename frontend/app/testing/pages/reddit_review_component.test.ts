// @vitest-environment node
/**
 * Approving a Reddit post sends back the version of the words the reviewer
 * read, so words that changed since are not approved unread.
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ queue: vi.fn(), change: vi.fn(), template: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/reddit', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/reddit')>()),
    get_reddit_review_queue: api.queue,
    approve_reddit_change: api.change,
    approve_reddit_template: api.template,
}))
vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ 'reddit.approvals.manage': true }),
    can: () => true,
}))

import Review from '@/pages/partials/reddit_review_component.astro'

const item = {
    template_id: 4,
    change_id: 9,
    corporation_id: 98000001,
    corporation_name: 'Rattini Tribe',
    first_approval: false,
    current_title: 'Join us',
    current_content: 'Old words',
    requested_title: 'Join us',
    requested_content: 'New words',
    submitted_by: 'Ceo',
    submitted_at: '2026-12-20T00:00:00Z',
    version: 'words-1',
}

async function render(form?: Record<string, string>) {
    const container = await AstroContainer.create()
    const request = new Request('http://localhost:4321/partials/reddit_review_component/', form
        ? { method: 'POST', body: new URLSearchParams(form), headers: { 'content-type': 'application/x-www-form-urlencoded' } }
        : {})
    return (await container.renderToResponse(Review, { request })).text()
}

beforeEach(() => {
    api.queue.mockReset().mockResolvedValue({ items: [item] })
    api.change.mockReset().mockResolvedValue({ changed: true, notified: true })
    api.template.mockReset().mockResolvedValue({ changed: true, notified: true })
})

test('the approve form carries the version of the words it shows', async () => {
    expect(await render()).toMatch(/<input[^>]*name="version"[^>]*value="words-1"/)
})

test('approving sends the version that was read', async () => {
    await render({ action: 'approve_change', id: '9', version: 'words-1' })
    expect(api.change).toHaveBeenCalledWith('token', 9, 'words-1')
    await render({ action: 'approve_template', id: '4', version: 'words-1' })
    expect(api.template).toHaveBeenCalledWith('token', 4, 'words-1')
})

test('words that changed since show why, with the new words to read', async () => {
    api.change.mockRejectedValue(new Error('The post changed while you were reading it. Read it again.', { cause: 409 }))
    api.queue.mockResolvedValue({ items: [{ ...item, requested_content: 'Newer words', version: 'words-2' }] })
    const html = await render({ action: 'approve_change', id: '9', version: 'words-1' })
    expect(html).toContain('The post changed while you were reading it. Read it again.')
    expect(html).toContain('value="words-2"')
})
