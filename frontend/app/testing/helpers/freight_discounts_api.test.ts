// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({
    api_request: vi.fn(async () => null),
    api_response: vi.fn(async () => new Response('{}', { status: 200 })),
}))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
    api_response: client.api_response,
}))

import {
    add_freight_discount_code,
    get_freight_discount_code,
    get_freight_discount_codes,
    patch_freight_discount_code,
} from '@helpers/api.minmatar.org/freight_routes'
import { get_freight_quote, record_freight_discount_quote } from '@helpers/api.minmatar.org/freights'

type Options = { token?: string, method?: string, body?: unknown, allow?: number[] }
const sent = (mock: ReturnType<typeof vi.fn>) => mock.mock.lastCall as unknown as [string, Options]

beforeEach(() => {
    client.api_request.mockClear()
    client.api_response.mockClear()
})

test('the discount code editor calls the manage endpoints as the manager', async () => {
    await get_freight_discount_codes('token')
    expect(sent(client.api_request)[0].endsWith('/api/freight/manage/discount-codes')).toBe(true)

    await get_freight_discount_code('token', 7)
    expect(sent(client.api_request)[0].endsWith('/discount-codes/7')).toBe(true)
    expect(sent(client.api_request)[1].allow).toContain(404)

    const code = { code: 'SPRING15', percent: 15, last_day: '2099-01-31', all_routes: true, route_ids: [] }
    await add_freight_discount_code('token', code)
    expect(sent(client.api_request)[1]).toMatchObject({ method: 'POST', token: 'token', body: code })

    await patch_freight_discount_code('token', 7, { active: false })
    expect(sent(client.api_request)[1]).toMatchObject({ method: 'PATCH', body: { active: false } })
})

test('the quote sends the code, and a quote taken with it is logged', async () => {
    await get_freight_quote(1, 2, 100, 0, 'token', { discount_code: 'WINTER20' })
    expect(sent(client.api_response)[0]).toContain('discount_code=WINTER20')

    const haul = { origin_location_id: 1, destination_location_id: 2, m3: 100, collateral: 0, corporation_id: null, express: false, urgent: false, discount_code: 'WINTER20' }
    await record_freight_discount_quote(haul, 'token')
    expect(sent(client.api_response)[0].endsWith('/api/freight/discount-quotes')).toBe(true)
    expect(sent(client.api_response)[1]).toMatchObject({ method: 'POST', body: haul })
})
