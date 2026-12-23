import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { get_my_srp_totals, get_srp_roles, set_srp_program_role } from '@helpers/api.minmatar.org/srp'
import { is_srp_role } from '@helpers/srp_roles'
import { my_totals, support_role } from '../../rust/fixtures/features/srp_overview'

const fetch_mock = vi.fn()

const answer = (body: unknown) => fetch_mock.mockResolvedValue(new Response(JSON.stringify(body), {
    status: 200, headers: { 'Content-Type': 'application/json' },
}))

describe('Ship Reimbursement page requests', () => {
    beforeEach(() => vi.stubGlobal('fetch', fetch_mock))
    afterEach(() => { fetch_mock.mockReset(); vi.unstubAllGlobals() })

    it('reads the role cards and the pilot\'s totals', async () => {
        answer([support_role])
        expect(await get_srp_roles('token')).toEqual([support_role])
        expect(fetch_mock.mock.calls[0][0]).toMatch(/\/srp\/stats\/roles$/)

        answer(my_totals)
        expect(await get_my_srp_totals('token')).toEqual(my_totals)
        expect(fetch_mock.mock.calls[1][0]).toMatch(/\/srp\/stats\/mine$/)
    })

    it('saves a ship\'s fleet role', async () => {
        answer({ program_id: 7, fleet_role: 'cynos' })
        await set_srp_program_role('token', 7, 'cynos')
        const [url, options] = fetch_mock.mock.calls[0]
        expect(url).toMatch(/\/srp\/programs\/7$/)
        expect(options.method).toBe('PATCH')
        expect(JSON.parse(options.body)).toEqual({ fleet_role: 'cynos' })
    })

    it('knows a fleet role from any other value of the form', () => {
        expect(is_srp_role('force-auxiliaries')).toBe(true)
        expect(is_srp_role('tackle')).toBe(false)
        expect(is_srp_role(null)).toBe(false)
    })
})
