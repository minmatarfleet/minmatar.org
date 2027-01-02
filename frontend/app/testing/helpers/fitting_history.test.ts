import { describe, expect, it } from 'vitest'
import type { FittingChange, FittingChangeSwap } from '@dtypes/api.minmatar.org'
import { fitting_change_picture, fitting_change_summary, fitting_swap_text } from '@helpers/fitting_history'
import { useTranslations } from '@i18n/utils'

const t = useTranslations('en')
const change = (parts:Partial<FittingChange>):FittingChange => ({ date: '2026-10-03', pilot: null, notes: [], new_name: null, description: null, groups: [], modules: [], cargo: [], refits: [], ...parts })
const item = (name:string, count = 1) => ({ type_id: 1, name, count })
const swap = (old:FittingChangeSwap['old'], new_item:FittingChangeSwap['new'], in_slot = true) => fitting_swap_text({ old, new: new_item, in_slot }, 'en', t)

describe('fitting_change_summary', () => {
    it.each([
        [['Armor Plate'], 'Armor Plate'],
        [['Weapon Disruptor', 'Warp Scrambler'], 'Weapon Disruptor, Warp Scrambler'],
        [['Weapon Disruptor', 'Warp Scrambler', 'Stasis Web'], 'Weapon Disruptor, Warp Scrambler +1'],
        // 38 characters fit, 39 don't.
        [['a'.repeat(18), 'b'.repeat(18), 'c'], `${'a'.repeat(18)}, ${'b'.repeat(18)} +1`],
        [['a'.repeat(18), 'b'.repeat(19), 'c'], `${'a'.repeat(18)} +2`],
        [['a'.repeat(18), 'b'.repeat(19)], `${'a'.repeat(18)} +1`],
    ])('names the modules of %j', (groups, expected) => {
        expect(fitting_change_summary(change({ groups }), t)).toBe(expected)
    })

    it('says something else only when no module changed, the most telling first', () => {
        const refit = { name: 'Omni', change: 'added' as const }
        const cargo = [{ in_slot: false, old: null, new: item('Paste') }]
        expect(fitting_change_summary(change({ groups: ['Armor Plate'], refits: [refit], cargo }), t)).toBe('Armor Plate')
        expect(fitting_change_summary(change({ refits: [refit], cargo, new_name: 'X' }), t)).toBe('1 refit')
        expect(fitting_change_summary(change({ refits: [refit, refit, refit] }), t)).toBe('3 refits')
        expect(fitting_change_summary(change({ cargo, new_name: 'X' }), t)).toBe('Cargo')
        expect(fitting_change_summary(change({ new_name: 'X', description: 'changed' }), t)).toBe('Name')
        expect(fitting_change_summary(change({ description: 'removed' }), t)).toBe('Description')
    })
})

describe('fitting_change_picture', () => {
    const of = (type_id:number | null) => ({ type_id, name: 'x', count: 1 })
    const swapped = (old:number | null, now:number | null) => ({ in_slot: true, old: old === null ? null : of(old), new: now === null ? null : of(now) })
    const refits = [{ name: 'Omni', change: 'added' as const }]

    it('is the first module that changed, the new one or else the one taken off', () => {
        expect(fitting_change_picture(change({ modules: [swapped(1, 2), swapped(3, 4)], cargo: [swapped(5, 6)] }))).toBe(2)
        expect(fitting_change_picture(change({ modules: [swapped(1, null)] }))).toBe(1)
    })

    it('is the first cargo item when no module changed', () => {
        expect(fitting_change_picture(change({ cargo: [swapped(null, 6)] }))).toBe(6)
    })

    it('is the ship for a new name, text or refit, and for an item we do not know', () => {
        expect(fitting_change_picture(change({ new_name: 'X' }))).toBeNull()
        expect(fitting_change_picture(change({ refits, cargo: [swapped(null, 6)] }))).toBeNull()
        expect(fitting_change_picture(change({ modules: [{ in_slot: true, old: null, new: of(null) }] }))).toBeNull()
    })
})

describe('fitting_swap_text', () => {
    it('gives a swap one count when both sides have the same', () => {
        expect(swap(item('Old', 2), item('New', 2))).toMatchObject({ old: 'Old', was: 'was Old', new: 'New', count: 2, removed: false })
    })

    it('gives each side its own count when they differ', () => {
        expect(swap(item('Hail S', 2000), item('Hail S', 1500), false)).toMatchObject({ old: 'Hail S ×2,000', was: 'was Hail S ×2,000', new: 'Hail S ×1,500', count: 1 })
    })

    it('calls a missing side an empty slot, or nothing in the cargo', () => {
        expect(swap(null, item('New', 3))).toMatchObject({ old: 'Empty slot', was: 'was an empty slot', old_id: null, count: 3 })
        expect(swap(item('Old'), null)).toMatchObject({ new: 'Empty slot', removed: true, new_id: null })
        expect(swap(null, item('Paste', 50), false)).toMatchObject({ old: 'Nothing', was: 'was nothing', count: 50 })
    })

    it('keeps a name with a dollar sign as it is', () => {
        expect(swap(item('A $& B'), null).was).toBe('was A $& B')
    })
})
