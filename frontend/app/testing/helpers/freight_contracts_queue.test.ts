import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { FreightContract } from '@dtypes/api.minmatar.org'

const api = vi.hoisted(() => ({ contracts: [] as unknown[], total: 0, asked: [] as { q: string, limit: number, offset: number }[] }))

vi.mock('@helpers/api.minmatar.org/freights', () => ({
    get_contracts: vi.fn(async () => api.contracts),
    get_contracts_history: vi.fn(async (query) => {
        api.asked.push(query)
        return { items: api.contracts.slice(query.offset, query.offset + query.limit), total: api.total, limit: query.limit, offset: query.offset }
    }),
    get_freight_destinations: vi.fn(),
    get_freight_quote_options: vi.fn(),
    get_freight_systems: vi.fn(),
}))

const {
    fetch_freight_contracts,
    fetch_freight_history,
    filter_freight_contracts_by_location,
    freight_contract_expiry,
    freight_contracts_updated_at,
    freight_history_params,
} = await import('@helpers/fetching/freights')

const HOUR = 60 * 60 * 1000
const NOW = new Date('2026-12-06T12:00:00Z')

function contract(contract_id: number, fields: Partial<FreightContract> = {}): FreightContract {
    return {
        kind: 'standard',
        contract_id,
        status: 'outstanding',
        start_location_name: 'Jita',
        end_location_name: 'Amamake',
        volume: 1000,
        collateral: 0,
        reward: 1,
        date_issued: '2026-12-01T00:00:00Z',
        date_completed: null,
        date_expired: null,
        issuer_id: 1,
        issuer_character_name: 'Pilot',
        completed_by_id: null,
        completed_by_character_name: null,
        updated_at: null,
        ...fields,
    } as FreightContract
}

describe('fetch_freight_contracts', () => {
    beforeEach(() => {
        api.contracts = []
    })

    it('keeps the backend queue order for open contracts', async () => {
        api.contracts = [
            contract(3, { kind: 'express', date_issued: '2026-12-03T00:00:00Z' }),
            contract(1, { date_issued: '2026-12-01T00:00:00Z' }),
            contract(2, { date_issued: '2026-12-02T00:00:00Z' }),
            contract(9, { issuer_id: null }),
        ]

        const ids = (await fetch_freight_contracts()).map(row => row.contract_id)

        expect(ids).toEqual([3, 1, 2])
    })
})

describe('fetch_freight_history', () => {
    beforeEach(() => {
        api.contracts = Array.from({ length: 120 }, (_, index) => contract(index + 1, { status: 'finished' }))
        api.total = 120
        api.asked = []
    })

    it('asks for one page of 50, in the backend order', async () => {
        const history = await fetch_freight_history('jita', 2)

        expect(api.asked).toEqual([{ q: 'jita', limit: 50, offset: 50 }])
        expect(history.items.map(row => row.contract_id).slice(0, 2)).toEqual([51, 52])
        expect([history.page, history.total]).toEqual([2, 120])
    })

    it('gives the last page when asked for one past the end', async () => {
        const history = await fetch_freight_history('', 9)

        expect(history.page).toBe(3)
        expect(history.items).toHaveLength(20)
    })

    it('gives an empty first page when nothing matches', async () => {
        api.contracts = []
        api.total = 0

        const history = await fetch_freight_history('nobody', 1)

        expect(api.asked).toHaveLength(1)
        expect([history.page, history.items]).toEqual([1, []])
    })
})

describe('freight_history_params', () => {
    const params = (query: string) => freight_history_params(new URLSearchParams(query))

    it('reads the search and the page, and falls back to the first', () => {
        expect(params('q=%20jita%20&page=3')).toEqual({ q: 'jita', page: 3 })
        for (const query of ['', 'page=0', 'page=-2', 'page=x'])
            expect(params(query)).toEqual({ q: '', page: 1 })
    })

    it('cuts a search to what the API takes', () => {
        expect(params(`q=${'a'.repeat(140)}`).q).toHaveLength(100)
    })
})

describe('contracts whose details the API left out', () => {
    const hidden = contract(1, { status: 'finished', start_location_name: null, end_location_name: null, reward: null, collateral: null })

    it('match no location', () => {
        expect(filter_freight_contracts_by_location([hidden, contract(2)], 'jita').map(row => row.contract_id)).toEqual([2])
        expect(filter_freight_contracts_by_location([hidden], null)).toEqual([hidden])
    })
})

describe('freight_contracts_updated_at', () => {
    it('is the newest sync, or null when none says', () => {
        expect(freight_contracts_updated_at([
            { updated_at: '2026-12-01T00:00:00Z' },
            { updated_at: null },
            { updated_at: '2026-12-02T00:00:00Z' },
        ])).toEqual(new Date('2026-12-02T00:00:00Z'))
        expect(freight_contracts_updated_at([{ updated_at: null }])).toBeNull()
        expect(freight_contracts_updated_at([])).toBeNull()
    })
})

describe('freight_contract_expiry', () => {
    const expiring_in = (hours: number) => new Date(NOW.getTime() + hours * HOUR).toISOString()

    it('pulses within 6 hours and turns red within a day', () => {
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(5) }, NOW)).toBe('imminent')
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(6) }, NOW)).toBe('imminent')
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(20) }, NOW)).toBe('soon')
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(30) }, NOW)).toBeNull()
    })

    it('never flags a taken, lapsed or undated contract', () => {
        expect(freight_contract_expiry({ status: 'in_progress', date_expired: expiring_in(2) }, NOW)).toBeNull()
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: expiring_in(-1) }, NOW)).toBeNull()
        expect(freight_contract_expiry({ status: 'outstanding', date_expired: null }, NOW)).toBeNull()
    })
})
