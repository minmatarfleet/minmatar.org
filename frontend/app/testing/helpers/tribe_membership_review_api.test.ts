// @vitest-environment node
import { beforeEach, describe, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(), api_response: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
    api_response: client.api_response,
}))

import * as tribes from '@helpers/api.minmatar.org/tribes'

const route = (url: string) => url.slice(url.indexOf('/api/'))

beforeEach(() => {
    client.api_request.mockReset()
    client.api_response.mockReset()
    client.api_request.mockResolvedValue({})
    client.api_response.mockResolvedValue(new Response(null, { status: 204 }))
})

describe('chief membership review', () => {
    test('the queue, one review and the audit log read the group', async () => {
        await tribes.get_membership_queue('tok', 2, 4, 'requests')
        await tribes.get_membership_review('tok', 2, 4, 9)
        await tribes.get_membership_audit('tok', 2, 4)

        expect(client.api_request.mock.calls.map(([url, options]) => [route(url), options.token])).toEqual([
            ['/api/tribes/2/groups/4/membership-queue?view=requests', 'tok'],
            ['/api/tribes/2/groups/4/memberships/9/review', 'tok'],
            ['/api/tribes/2/groups/4/membership-audit', 'tok'],
        ])
    })

    test('mark inactive is a removal that says so', async () => {
        await tribes.delete_membership('tok', 2, 4, 9, true)
        await tribes.delete_membership('tok', 2, 4, 9)

        expect(client.api_response.mock.calls.map(([url, options]) => [options.method, route(url)])).toEqual([
            ['DELETE', '/api/tribes/2/groups/4/memberships/9?inactive=true'],
            ['DELETE', '/api/tribes/2/groups/4/memberships/9'],
        ])
    })
})
