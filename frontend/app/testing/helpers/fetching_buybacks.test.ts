// @vitest-environment node
import { expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ get_buyback_contracts: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/buybacks', () => ({ get_buyback_contracts: api.get_buyback_contracts }))

import { fetch_buyback_contracts } from '@helpers/fetching/buybacks'

const contract = (id: number, status: string, date_issued: string, date_completed: string | null = null) =>
    ({ contract_id: id, status, date_issued, date_completed })

test('sorts by status, then newest issued first, the date the table shows', async () => {
    api.get_buyback_contracts.mockResolvedValue([
        // Completed late but issued early: it must not jump above newer contracts.
        contract(1, 'finished', '2026-11-01T00:00:00Z', '2026-12-05T00:00:00Z'),
        contract(2, 'finished', '2026-11-20T00:00:00Z', '2026-11-21T00:00:00Z'),
        contract(3, 'outstanding', '2026-10-01T00:00:00Z'),
        contract(4, 'finished', '2026-11-10T00:00:00Z', '2026-11-11T00:00:00Z'),
    ])

    const sorted = await fetch_buyback_contracts(true)

    expect(sorted.map((c) => c.contract_id)).toEqual([3, 2, 4, 1])
})
