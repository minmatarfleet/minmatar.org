import { describe, expect, it } from 'vitest'
import { in_variant, navy_ships, pick_again_hulls, pick_again_text, shown_variant, variant_at, variant_choices, type DoctrineVariant } from '@helpers/doctrine_variants'
import { useTranslations } from '@i18n/utils'

const t = useTranslations('en')
const HOME = 1022167642188
const AWAY = 60015176

const doctrine = {
    navy_variant: true,
    default_variant: 'navy' as DoctrineVariant,
    staging_variants: [
        { location_id: HOME, name: 'Amamake', variant: 'navy' as DoctrineVariant },
        { location_id: AWAY, name: 'Assah', variant: 'open' as DoctrineVariant },
    ],
}
const placed = (id:number, ship_id:number, ...variants:DoctrineVariant[]) => ({ id, ship_id, variants })

describe('which variant is shown', () => {
    it('is the one in the address, else the home staging\'s default', () => {
        expect(shown_variant(doctrine, 'open')).toBe('open')
        expect(shown_variant(doctrine, null)).toBe('navy')
        expect(shown_variant(doctrine, 'pirate')).toBe('navy')
    })

    it('is none for a doctrine without a Navy variant, whatever the address says', () => {
        expect(shown_variant({ ...doctrine, navy_variant: false }, 'navy')).toBeNull()
        expect(variant_at({ ...doctrine, navy_variant: false }, HOME)).toBeNull()
    })

    it('is the staging\'s default for a fleet, and Open where there is none', () => {
        expect(variant_at(doctrine, HOME)).toBe('navy')
        expect(variant_at(doctrine, AWAY)).toBe('open')
        expect(variant_at(doctrine, 1)).toBe('open')
        expect(variant_at(doctrine, null)).toBe('open')
    })
})

describe('in_variant', () => {
    const ships = { primary_fittings: [placed(1, 644, 'navy', 'open')], support_fittings: [placed(2, 625, 'navy'), placed(3, 11987, 'open')] }

    it('leaves out the other variant\'s ships', () => {
        expect(in_variant(ships, 'navy').support_fittings.map(({ id }) => id)).toEqual([2])
        expect(in_variant(ships, 'open').support_fittings.map(({ id }) => id)).toEqual([3])
        expect(in_variant(ships, 'open').primary_fittings).toHaveLength(1)
    })

    it('leaves a doctrine without variants as it is', () => {
        expect(in_variant(ships, null)).toBe(ships)
    })
})

describe('who has to pick again', () => {
    const ships = { primary_fittings: [placed(1, 644, 'navy'), placed(1, 644, 'open')], support_fittings: [placed(2, 625, 'navy'), placed(4, 634, 'navy')] }
    const pilots = (...ids:(number | null)[]) => ids.map((fitting_id) => ({ fitting_id }))

    it('counts the pilots per ship, the most first', () => {
        expect(pick_again_hulls(ships, 'open', pilots(4, 2, 2, 2), new Set())).toEqual([{ ship_id: 625, count: 3 }, { ship_id: 634, count: 1 }])
    })

    it('leaves out a fit both variants have in their own way, one the FC added, and a pilot\'s own hull', () => {
        expect(pick_again_hulls(ships, 'open', pilots(1, 2, null), new Set([2]))).toEqual([])
    })

    it('says so in one line', () => {
        expect(pick_again_text([{ name: 'Augoror', count: 3 }], t)).toBe('3 Augoror pilots have to pick again.')
        expect(pick_again_text([{ name: 'Augoror', count: 1 }], t)).toBe('1 Augoror pilot has to pick again.')
        expect(pick_again_text([{ name: 'Augoror', count: 2 }, { name: 'Maller', count: 1 }], t)).toBe('3 pilots have to pick again: 2 Augoror, 1 Maller.')
        expect(pick_again_text([], t)).toBeNull()
    })
})

describe('variant_choices', () => {
    const form = (fields:Record<string, string>) => {
        const data = new FormData()
        for (const [name, value] of Object.entries(fields)) data.set(name, value)
        return data
    }

    it('reads the switch and each staging\'s default', () => {
        expect(variant_choices(form({ navy_variant: 'true', [`default_variant_${HOME}`]: 'navy', [`default_variant_${AWAY}`]: 'pirate' })))
            .toEqual({ navy_variant: true, default_variants: { [HOME]: 'navy' } })
    })

    it('sends no defaults while it is off, and nothing from a form without the switch', () => {
        expect(variant_choices(form({ navy_variant: 'false', [`default_variant_${HOME}`]: 'navy' }))).toEqual({ navy_variant: false })
        expect(variant_choices(form({ name: 'Typhoons' }))).toEqual({})
    })
})

describe('navy_ships', () => {
    const form = (...fields:[string, string][]) => {
        const data = new FormData()
        for (const [name, value] of fields) data.append(name, value)
        return data
    }
    const ships:[string, string][] = [['primary', '1'], ['navy_primary', '1'], ['navy_primary', '2'], ['navy_page_role_2', 'damage'], ['navy_page_role_1', ''], ['page_role_1', 'tackle']]

    it('reads the Navy list apart from the Open one, each with its headings', () => {
        const found = navy_ships(form(['navy_variant', 'true'], ['navy_ships', 'true'], ['page_roles', 'true'], ...ships))
        expect(found.navy_composition).toEqual({ primary: [1, 2], secondary: [], support: [], utility: [], alts: [], capitals: [] })
        expect(found.navy_fleet_roles).toEqual({ 2: 'damage' })
    })

    it('says nothing while the switch is off or the list was never opened, so the API decides', () => {
        expect(navy_ships(form(['navy_variant', 'false'], ['navy_ships', 'true'], ...ships))).toEqual({})
        expect(navy_ships(form(['navy_variant', 'true'], ['navy_ships', 'false'], ...ships))).toEqual({})
        expect(navy_ships(form(['navy_variant', 'true'], ...ships))).toEqual({})
    })

    it('leaves the headings out when the form has none', () => {
        expect(navy_ships(form(['navy_variant', 'true'], ['navy_ships', 'true'], ...ships))).not.toHaveProperty('navy_fleet_roles')
    })
})
