import { beforeEach, expect, test, vi } from 'vitest'

const { fetch_orders_by_locations } = vi.hoisted(() => ({ fetch_orders_by_locations: vi.fn() }))
vi.mock('@helpers/fetching/industry', () => ({ fetch_orders_by_locations }))

import { load_industry_orders_page } from '@helpers/fetching/industry_orders_page'

beforeEach(() => { fetch_orders_by_locations.mockReset() })

test('the orders pages ask for the orders once, open or past', async () => {
    fetch_orders_by_locations.mockResolvedValue([{ location_name: 'Amamake' }])
    expect(await load_industry_orders_page('token', 'Anywhere', true)).toEqual({ orders_locations: [{ location_name: 'Amamake' }], fetching_error: false })
    expect(fetch_orders_by_locations).toHaveBeenCalledExactlyOnceWith('token', 'Anywhere', true)
})

test('orders that do not load show the error, not an empty list without a word', async () => {
    const error = new Error('no answer')
    fetch_orders_by_locations.mockRejectedValue(error)
    expect(await load_industry_orders_page('token', 'Anywhere')).toEqual({ orders_locations: [], fetching_error: error })
})
