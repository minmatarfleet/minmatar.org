import { describe, expect, test, vi } from 'vitest'
import type { DoctrineReadiness } from '@dtypes/api.minmatar.org'
import type { DoctrineType, FittingItem } from '@dtypes/layout_components'
import { doctrine_gap_notice } from '@helpers/doctrine_gap'
import { fitting_view_attributes } from '@helpers/fitting_view'
import { useTranslations } from '@i18n/utils'

vi.mock('@helpers/i18n', async (original) => ({ ...(await original<object>()) }))

const context = { lang: 'en', t: useTranslations('en'), translatePath: (path: string) => path } as Parameters<typeof doctrine_gap_notice>[2]
const fit = (id: number, ship_id: number, ship_name: string) => ({ id, ship_id, ship_name, fitting_name: `[FL33T] ${ship_name} ${id}` }) as FittingItem
const doctrine = {
    id: 1, name: 'Sacs', primary_fittings: [fit(1, 10, 'Sacrilege'), fit(2, 10, 'Sacrilege')], support_fittings: [fit(3, 11, 'Guardian')],
    utility_fittings: [fit(4, 12, 'Huginn')], secondary_fittings: [], capitals_fittings: [], alts_fittings: [],
} as unknown as DoctrineType
type Gap = NonNullable<DoctrineReadiness['gap']>
const readiness = (gap: Partial<Gap> & Pick<Gap, 'kind' | 'fitting_ids'>, extra: Partial<DoctrineReadiness> = {}): DoctrineReadiness => ({
    doctrine_id: 1, academy: false, ready: false, ready_fitting_ids: [], away: [], to_name: 'Providence', to_location_id: 77,
    gap: { from_name: null, on_contract: false, owns_other: false, days: null, ...gap }, ...extra,
})
const notice = (state: DoctrineReadiness | null) => doctrine_gap_notice(doctrine, state, context)

describe('what a pilot is missing for a doctrine', () => {
    test('nothing is said when they are ready or the site cannot tell', () => {
        expect(notice(null)).toBeNull()
        expect(notice({ ...readiness({ kind: 'no_ship', fitting_ids: [1] }), gap: null })).toBeNull()
        // A ship taken out of the doctrine since.
        expect(notice(readiness({ kind: 'no_ship', fitting_ids: [99] }))).toBeNull()
    })

    test('ships somewhere else are named with where they are, and freight takes them there', () => {
        expect(notice(readiness({ kind: 'elsewhere', fitting_ids: [3], from_name: 'Amamake' }))).toEqual({
            text: 'Your Guardian is in Amamake, not Providence.', ship_ids: [11],
            link: { label: 'Send by freight', href: '/market/freight/calculator/?to=77' },
        })
        // Two fits of one hull are one ship.
        expect(notice(readiness({ kind: 'elsewhere', fitting_ids: [1, 2, 3], from_name: 'Amamake' }))?.text).toBe('Your Sacrilege and Guardian are in Amamake, not Providence.')
        const many = notice(readiness({ kind: 'elsewhere', fitting_ids: [1, 3, 4], from_name: 'Amamake' }))
        expect(many?.text).toBe('Your Sacrilege and 2 more ships are in Amamake, not Providence.')
        expect(many?.ship_ids).toEqual([10, 11])
    })

    test("a place the viewer may not be told is not named, and freight isn't offered there", () => {
        const hidden = notice(readiness({ kind: 'elsewhere', fitting_ids: [3], from_name: 'Amamake' }, { to_name: null, to_location_id: null }))
        expect(hidden).toEqual({ text: 'Your Guardian isn’t where this doctrine is flown.', ship_ids: [11], link: undefined })
        expect(notice(readiness({ kind: 'elsewhere', fitting_ids: [3] }))?.text).toBe('Your Guardian isn’t in Providence.')
    })

    test('no ship points to contracts only when one is there', () => {
        const on_contract = notice(readiness({ kind: 'no_ship', fitting_ids: [1], on_contract: true }))
        expect(on_contract?.text).toBe('You have no ship for this doctrine. It’s available on contracts.')
        expect(on_contract?.link?.label).toBe('See contracts')
        const none = notice(readiness({ kind: 'no_ship', fitting_ids: [1], owns_other: true }))
        expect(none?.text).toBe('You have no ship you can fly for this doctrine. It’s not on contracts, so buy one in Jita.')
        expect(none?.link?.label).toBe('Send by freight')
    })

    test('missing skills say how long and open that skill plan', () => {
        expect(notice(readiness({ kind: 'skills', fitting_ids: [3], days: 12 }))).toEqual({
            text: 'Your Guardian is closest, with 12 days of training left.', ship_ids: [11],
            train: { fitting_id: 3, fitting_name: '[FL33T] Guardian 3' },
        })
        expect(notice(readiness({ kind: 'skills', fitting_ids: [3], days: 1 }))?.text).toContain('1 day of')
    })
})

describe("a ship's link to its fit", () => {
    const link = (extra: object = {}) => fitting_view_attributes({ fitting_id: 3, fitting_name: 'Guardian', translatePath: context.translatePath, ...extra })

    test('tells the opened fit which doctrine it came from', () => {
        expect(JSON.stringify(link({ doctrine_id: 4 }))).toContain('doctrine_id=4')
        expect(JSON.stringify(link())).not.toContain('doctrine_id')
    })

    test('an Academy ship asks first', () => {
        const asking = JSON.stringify(link({ ask_first: { title: 'The Rifter is for Academy pilots', accept_label: 'Open fit', cancel_label: 'Cancel' } }))
        expect(asking).toContain('show_confirm_dialog')
        expect(asking).toContain('The Rifter is for Academy pilots')
        expect(JSON.stringify(link())).not.toContain('show_confirm_dialog')
    })
})
