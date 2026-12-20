// @vitest-environment node
import { beforeEach, describe, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(), api_response: vi.fn(), api_status_is: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
    api_response: client.api_response,
    api_status_is: client.api_status_is,
}))

import * as changes from '@helpers/api.minmatar.org/doctrine_changes'
import * as admin from '@helpers/api.minmatar.org/fitting_admin'
import * as fleets from '@helpers/api.minmatar.org/fleets'
import * as freight from '@helpers/api.minmatar.org/freight_routes'
import * as industry from '@helpers/api.minmatar.org/industry_manage'
import * as learning from '@helpers/api.minmatar.org/learning_manage'
import * as plans from '@helpers/api.minmatar.org/skill_plans'
import * as srp from '@helpers/api.minmatar.org/srp'
import { can_admin_fittings } from '@helpers/doctrine_editor'
import type { GateContext } from '@helpers/gates'

/** The path after the API host, so the host the build injects does not matter. */
const route = (url: string) => url.slice(url.indexOf('/api/'))

/** Every request made so far as [method, path, token, body]. */
const calls = () => client.api_request.mock.calls.map(([url, options]) => [
    options?.method ?? 'GET', route(url), options?.token, options?.body,
])

beforeEach(() => {
    client.api_request.mockReset()
    client.api_response.mockReset()
    client.api_status_is.mockReset()
    client.api_request.mockResolvedValue({ ok: true })
})

test('doctrine change requests go out with the token and their body', async () => {
    await changes.submit_doctrine_change('tok', 4, { note: 'swap' } as any)
    await changes.get_my_proposals('tok')
    await changes.withdraw_proposal('tok', 'fitting', 8)
    await changes.withdraw_proposal('tok', 'doctrine', 9)
    await changes.submit_new_fitting_proposal('tok', { name: 'new' } as any)

    expect(calls()).toEqual([
        ['POST', '/api/doctrines/4/change-requests', 'tok', { note: 'swap' }],
        ['GET', '/api/change-requests/mine', 'tok', undefined],
        ['POST', '/api/change-requests/fitting/8/withdraw', 'tok', undefined],
        ['POST', '/api/change-requests/doctrine/9/withdraw', 'tok', undefined],
        ['POST', '/api/fittings/proposals', 'tok', { name: 'new' }],
    ])
})

describe('fitting administration', () => {
    test('reads, writes and retire/restore use the catalog kind in the path', async () => {
        await admin.get_admin_fitting('tok', 3)
        await admin.create_fitting('tok', { name: 'f' } as any)
        await admin.update_fitting('tok', 3, { name: 'g' } as any)
        await admin.set_skill_overrides('tok', 3, { overrides: [] } as any)
        await admin.retire_item('tok', 'fittings', 3)
        await admin.restore_item('tok', 'doctrines', 5)
        await admin.get_retired('tok', 'doctrines')

        expect(calls()).toEqual([
            ['GET', '/api/fittings/3/admin', 'tok', undefined],
            ['POST', '/api/fittings/admin', 'tok', { name: 'f' }],
            ['PUT', '/api/fittings/3/admin', 'tok', { name: 'g' }],
            ['PUT', '/api/fittings/3/skill-overrides', 'tok', { overrides: [] }],
            ['POST', '/api/fittings/3/admin/retire', 'tok', {}],
            ['POST', '/api/doctrines/5/admin/restore', 'tok', {}],
            ['GET', '/api/doctrines/admin/retired', 'tok', undefined],
        ])
    })

    test('doctrines, history and proposals', async () => {
        await admin.create_doctrine('tok', { name: 'd' } as any)
        await admin.update_doctrine('tok', 5, { name: 'e' } as any)
        await admin.set_protection('tok', 5, 'locked')
        await admin.get_history('tok', 'fittings', 3)
        await admin.restore_version('tok', 'doctrines', 5, 12)
        await admin.propose_retire('tok', 'fittings', 3, 'obsolete')
        await admin.propose_refit('tok', 3, { items: [] } as any)
        await admin.propose_substitution('tok', 3, { from: 1 } as any)
        await admin.propose_doctrine('tok', { name: 'p' } as any)

        expect(calls()).toEqual([
            ['POST', '/api/doctrines/admin', 'tok', { name: 'd' }],
            ['PUT', '/api/doctrines/5/admin', 'tok', { name: 'e' }],
            ['POST', '/api/doctrines/5/admin/protection', 'tok', { type: 'locked' }],
            ['GET', '/api/fittings/3/history', 'tok', undefined],
            ['POST', '/api/doctrines/5/history/12/restore', 'tok', {}],
            ['POST', '/api/fittings/3/retire-proposals', 'tok', { note: 'obsolete' }],
            ['POST', '/api/fittings/3/refit-proposals', 'tok', { items: [] }],
            ['POST', '/api/fittings/3/substitution-proposals', 'tok', { from: 1 }],
            ['POST', '/api/doctrines/proposals', 'tok', { name: 'p' }],
        ])
    })

    test('an error from the API reaches the caller', async () => {
        client.api_request.mockRejectedValue(new Error('Error retiring: HTTP 403'))
        await expect(admin.retire_item('tok', 'fittings', 3)).rejects.toThrow('Error retiring')
    })
})

test('fleet mail reads allow a 403 and writes carry the mail', async () => {
    await fleets.get_fleet_mail('tok', 6)
    await fleets.send_fleet_mail('tok', 6, { subject: 'hi' } as any)
    await fleets.retry_fleet_mail('tok', 6, 2)

    expect(client.api_request.mock.calls[0][1].allow).toEqual([403])
    expect(calls()).toEqual([
        ['GET', '/api/fleets/6/mails', 'tok', undefined],
        ['POST', '/api/fleets/6/mails', 'tok', { subject: 'hi' }],
        ['POST', '/api/fleets/6/mails/2/retry', 'tok', undefined],
    ])
})

describe('freight management', () => {
    test('routes, settings, pricing and systems', async () => {
        await freight.get_freight_manage_routes('tok')
        await freight.add_freight_route('tok', { name: 'r' } as any)
        await freight.patch_freight_route('tok', 4, { active: false } as any)
        await freight.delete_freight_route('tok', 4)
        await freight.get_freight_service_settings('tok')
        await freight.patch_freight_service_settings('tok', { disclaimer: 'x' } as any)
        await freight.quote_freight_route('tok', { collateral: 1 } as any)
        await freight.get_freight_pricing('tok')
        await freight.patch_freight_pricing('tok', { rate: 2 } as any)
        await freight.get_freight_manage_systems('tok')
        await freight.add_freight_systems('tok', ['Jita', 'Amamake'])
        await freight.remove_freight_system('tok', 30000142)

        expect(calls()).toEqual([
            ['GET', '/api/freight/manage/routes', 'tok', undefined],
            ['POST', '/api/freight/manage/routes', 'tok', { name: 'r' }],
            ['PATCH', '/api/freight/manage/routes/4', 'tok', { active: false }],
            ['DELETE', '/api/freight/manage/routes/4', 'tok', undefined],
            ['GET', '/api/freight/manage/settings', 'tok', undefined],
            ['PATCH', '/api/freight/manage/settings', 'tok', { disclaimer: 'x' }],
            ['POST', '/api/freight/manage/routes/quote', 'tok', { collateral: 1 }],
            ['GET', '/api/freight/manage/pricing', 'tok', undefined],
            ['PATCH', '/api/freight/manage/pricing', 'tok', { rate: 2 }],
            ['GET', '/api/freight/manage/systems', 'tok', undefined],
            ['POST', '/api/freight/manage/systems', 'tok', { names: ['Jita', 'Amamake'] }],
            ['DELETE', '/api/freight/manage/systems/30000142', 'tok', undefined],
        ])
        // the reads answer null for a pilot without access instead of throwing
        expect(client.api_request.mock.calls[0][1].allow).toEqual([403])
    })

    test('the change log and the pricing preview build their query strings', async () => {
        await freight.get_freight_change_log('tok')
        await freight.get_freight_change_log('tok', 50, 10)
        await freight.get_freight_pricing_preview('tok')
        await freight.get_freight_pricing_preview('tok', { origin_system_id: 1, destination_system_id: null, collateral: 0 })

        expect(calls().map(([, path]) => path)).toEqual([
            '/api/freight/manage/changelog?offset=0&limit=50',
            '/api/freight/manage/changelog?offset=50&limit=10',
            '/api/freight/manage/pricing/preview',
            '/api/freight/manage/pricing/preview?origin_system_id=1&collateral=0',
        ])
    })

    test('station types, service corporations and discount codes', async () => {
        await freight.get_freight_blocked_station_types('tok')
        await freight.block_freight_station_type('tok', 'Gallente Station')
        await freight.block_freight_station_type('tok', 'Amarr Station', 'slow')
        await freight.unblock_freight_station_type('tok', 5)
        await freight.get_freight_service_corporations('tok')
        await freight.add_freight_service_corporation('tok', 'RATS')
        await freight.remove_freight_service_corporation('tok', 98)
        await freight.get_freight_discount_codes('tok')
        await freight.get_freight_discount_code('tok', 7)
        await freight.add_freight_discount_code('tok', { code: 'A' } as any)
        await freight.patch_freight_discount_code('tok', 7, { active: false } as any)

        const base = '/api/freight/manage'
        expect(calls()).toEqual([
            ['GET', `${base}/blocked-station-types`, 'tok', undefined],
            ['POST', `${base}/blocked-station-types`, 'tok', { name: 'Gallente Station', note: '' }],
            ['POST', `${base}/blocked-station-types`, 'tok', { name: 'Amarr Station', note: 'slow' }],
            ['DELETE', `${base}/blocked-station-types/5`, 'tok', undefined],
            ['GET', `${base}/service-corporations`, 'tok', undefined],
            ['POST', `${base}/service-corporations`, 'tok', { name: 'RATS' }],
            ['DELETE', `${base}/service-corporations/98`, 'tok', undefined],
            ['GET', `${base}/discount-codes`, 'tok', undefined],
            ['GET', `${base}/discount-codes/7`, 'tok', undefined],
            ['POST', `${base}/discount-codes`, 'tok', { code: 'A' }],
            ['PATCH', `${base}/discount-codes/7`, 'tok', { active: false }],
        ])
        // an unknown corporation is null (404), an unknown code is null (403 or 404)
        const allow = (index: number) => client.api_request.mock.calls[index][1].allow
        expect(allow(5)).toEqual([404])
        expect(allow(8)).toEqual([403, 404])
    })
})

describe('industry management', () => {
    test('delivery locations and pricing', async () => {
        await industry.get_manage_delivery_locations('tok')
        await industry.get_manage_location_candidates('tok', 'Ama make')
        await industry.add_manage_delivery_location('tok', { location_id: 1 } as any)
        await industry.patch_manage_delivery_location('tok', 2, { active: false } as any)
        await industry.get_manage_pricing('tok', 'rifter')
        await industry.patch_manage_pricing('tok', 587, 'jita_buy')

        expect(calls()).toEqual([
            ['GET', '/api/industry/manage/delivery-locations', 'tok', undefined],
            ['GET', '/api/industry/manage/delivery-location-candidates?q=Ama+make', 'tok', undefined],
            ['POST', '/api/industry/manage/delivery-locations', 'tok', { location_id: 1 }],
            ['PATCH', '/api/industry/manage/delivery-locations/2', 'tok', { active: false }],
            ['GET', '/api/industry/manage/pricing?q=rifter', 'tok', undefined],
            ['PATCH', '/api/industry/manage/pricing/587', 'tok', { strategy: 'jita_buy' }],
        ])
    })

    test('cancelling an order sends the reason and returns nothing', async () => {
        client.api_response.mockResolvedValue(new Response(null, { status: 204 }))

        await expect(industry.cancel_order('tok', 11, 'duplicate')).resolves.toBeUndefined()

        const [url, options] = client.api_response.mock.calls[0]
        expect([route(url), options.method, options.token, options.body]).toEqual([
            '/api/industry/orders/11/cancel', 'POST', 'tok', { reason: 'duplicate' },
        ])
    })
})

test('learning management skillsets and doctrine plans', async () => {
    await learning.delete_manage_skillset('tok', 3)
    await learning.link_manage_skillset('tok', 3, { kind: 'required', doctrine_id: 8 })
    await learning.unlink_manage_skillset('tok', 3, 14)
    await learning.get_manage_doctrine_skill_plans('tok', 8)
    await learning.set_manage_doctrine_skill_plans('tok', 8, { required_plan_id: 1, recommended_plan_id: null })

    const base = '/api/learning/manage'
    expect(calls()).toEqual([
        ['DELETE', `${base}/skillsets/3`, 'tok', undefined],
        ['POST', `${base}/skillsets/3/links`, 'tok', { kind: 'required', doctrine_id: 8 }],
        ['DELETE', `${base}/skillsets/3/links/14`, 'tok', undefined],
        ['GET', `${base}/doctrines/8/skill-plans`, 'tok', undefined],
        ['PUT', `${base}/doctrines/8/skill-plans`, 'tok', { required_plan_id: 1, recommended_plan_id: null }],
    ])
})

test('skill plans are read for a doctrine and for a fitting', async () => {
    await plans.get_my_doctrine_skill_plans('tok', 8)
    await plans.get_my_fitting_skill_plan('tok', 21)

    expect(calls()).toEqual([
        ['GET', '/api/learning/skill-plans/doctrines/8', 'tok', undefined],
        ['GET', '/api/learning/skill-plans/fittings/21', 'tok', undefined],
    ])
})

describe('SRP reads', () => {
    test('the fleet list sends only the filters that are set', async () => {
        await srp.get_fleet_srp('tok', { fleet_id: 3, status: 'pending' } as any)
        await srp.get_fleet_srp('tok', {} as any)

        expect(calls().map(([, path]) => path)).toEqual([
            '/api/srp?fleet_id=3&status=pending',
            '/api/srp',
        ])
    })

    test('the review list asks for one fleet, a hundred at a time', async () => {
        await srp.get_fleet_srp_review('tok', 12)

        expect(calls()).toEqual([['GET', '/api/srp/v2/requests?fleet_id=12&limit=100', 'tok', undefined]])
    })
})

describe('the fittings.admin gate', () => {
    const context = (over: Partial<GateContext>): GateContext => ({
        user_id: 1, features: [], legacy_permissions: [], is_superuser: false,
        gate_source: 'features', led_corporations: [], ...over,
    })

    test('opens for a pilot holding the feature and shuts for one without', () => {
        expect(can_admin_fittings(context({ features: ['fittings.admin'] }))).toBe(true)
        expect(can_admin_fittings(context({ features: ['fittings.doctrine.propose'] }))).toBe(false)
    })

    test('in legacy mode it follows the Django permission', () => {
        const legacy = { gate_source: 'legacy' as const }
        expect(can_admin_fittings(context({ ...legacy, legacy_permissions: ['fittings.change_evefitting'] }))).toBe(true)
        expect(can_admin_fittings(context({ ...legacy, features: ['fittings.admin'] }))).toBe(false)
    })
})
