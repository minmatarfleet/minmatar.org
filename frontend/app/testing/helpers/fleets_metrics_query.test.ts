// @vitest-environment node
import { expect, test, vi } from 'vitest'

const api_request = vi.hoisted(() => vi.fn(async () => []))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<object>()),
    api_request,
}))

import { get_fleets_metrics } from '@helpers/api.minmatar.org/fleets'

test.each([
    [undefined, '/metrics'],
    [7, '/metrics?fleet_id=7'],
    [[7, 9], '/metrics?fleet_ids=7&fleet_ids=9'],
])('get_fleets_metrics(%j) asks for %s', async (ids, path) => {
    api_request.mockClear()
    await get_fleets_metrics('token', ids)
    expect(api_request).toHaveBeenCalledWith(expect.stringMatching(new RegExp(`${path.replace('?', '\\?')}$`)), expect.anything())
})
