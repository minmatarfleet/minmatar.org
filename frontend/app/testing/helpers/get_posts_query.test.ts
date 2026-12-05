// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_response: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_response: client.api_response,
}))

import { get_posts } from '@helpers/api.minmatar.org/posts'

test('a campaign filter and paging reach the posts API', async () => {
    client.api_response.mockResolvedValue(new Response('[]', { headers: { 'x-total-count': '0' } }))
    await get_posts({ campaign_id: 12, status: 'published', page_size: 50, page_num: 1 })
    const url = new URL(client.api_response.mock.calls[0][0], 'http://api.test')
    expect(url.searchParams.get('campaign_id')).toBe('12')
    expect(url.searchParams.get('page_num')).toBe('1')
    expect(url.searchParams.get('page_size')).toBe('50')
})
