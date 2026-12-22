import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { FreightContract } from '@dtypes/api.minmatar.org'

const api = vi.hoisted(() => ({ contracts: [] as unknown[] }))

vi.mock('@helpers/api.minmatar.org/freights', () => ({
    get_contracts: vi.fn(async () => api.contracts),
    get_freight_destinations: vi.fn(),
    get_freight_quote_options: vi.fn(),
    get_freight_systems: vi.fn(),
}))

const {
    fetch_freight_contracts,
    filter_freight_contracts_by_location,
    freight_contract_expiry,
    freight_contract_search_text,
    freight_contracts_updated_at,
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

        const ids = (await fetch_freight_contracts(false)).map(row => row.contract_id)

        expect(ids).toEqual([3, 1, 2])
    })

    it('keeps the backend order for history, with or without the delivery date', async () => {
        api.contracts = [
            contract(1, { status: 'finished', date_issued: '2026-12-01T00:00:00Z', date_completed: null }),
            contract(2, { status: 'finished', date_issued: '2026-12-02T00:00:00Z', date_completed: null }),
        ]

        const ids = (await fetch_freight_contracts(true)).map(row => row.contract_id)

        expect(ids).toEqual([1, 2])
    })
})

describe('contracts whose details the API left out', () => {
    const hidden = contract(1, { status: 'finished', start_location_name: null, end_location_name: null, reward: null, collateral: null })

    it('match no location', () => {
        expect(filter_freight_contracts_by_location([hidden, contract(2)], 'jita').map(row => row.contract_id)).toEqual([2])
        expect(filter_freight_contracts_by_location([hidden], null)).toEqual([hidden])
    })

    it('are searched by pilot, hauler, date and size', () => {
        const text = freight_contract_search_text({ ...hidden, completed_by_character_name: 'Auga Hauler' }, 'Dec 1, 2026')
        expect(text).toBe('dec 1, 2026 pilot auga hauler 1,000')
        expect(freight_contract_search_text(contract(2), 'Dec 1, 2026')).toContain('jita amamake')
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
