import { describe, expect, it } from 'vitest'

import type { FilterSet } from '@dtypes/layout_components'
import { button_count, button_label, clear_sets, is_picked, picked_count, picked_on_load } from '@helpers/filter_line'

/** What Alpine makes of an expression over the page's state. */
const run = (expression: string, state: Record<string, unknown>) =>
    new Function(...Object.keys(state), `return ${expression}`)(...Object.values(state))

const rigs: FilterSet = { label: 'Rigs', model: 'rigs', multiple: true, options: [{ value: 'a', label: 'Capitals' }, { value: 'b', label: 'Research' }] }
const view: FilterSet = { label: 'Locations', menu_label: 'All locations', model: 'view', none: 'all', counts: 'counts', options: [{ value: 'all', label: 'All' }, { value: 'staging', label: 'Staging' }] }
const size: FilterSet = { label: 'Ship size', model: 'size', options: [{ value: 'frigate', label: 'Frigate', count: 18 }] }

describe('filter_line', () => {
    it('keeps the name of a menu of ticks and counts what is ticked', () => {
        expect(run(button_label(rigs), { rigs: ['a', 'b'] })).toBe('Rigs')
        expect(run(button_count(rigs), { rigs: ['a', 'b'] })).toBe(2)
        expect(run(button_count(rigs), { rigs: [] })).toBe('')
        expect(run(is_picked(rigs), { rigs: [] })).toBe(false)
        expect(run(is_picked(rigs), { rigs: ['a'] })).toBe(true)
    })

    it('says which single choice is picked, with its number', () => {
        const counts = { all: 17, staging: 2 }
        expect(run(button_label(view), { view: 'all' })).toBe('All locations')
        expect(run(button_count(view), { view: 'all', counts })).toBe('')
        expect(run(button_label(view), { view: 'staging' })).toBe('Staging')
        expect(run(button_count(view), { view: 'staging', counts })).toBe(2)
        expect(run(button_count(view), { view: 'staging', counts: {} })).toBe(0)
    })

    it('has a choice that is always on, which nothing clears', () => {
        expect(run(button_label(size), { size: 'frigate' })).toBe('Frigate')
        expect(run(button_count(size), { size: 'frigate' })).toBe(18)
        expect(run(is_picked(size), { size: 'frigate' })).toBe(true)
        expect(picked_count(size)).toBe('0')
        expect(clear_sets([size])).toBe('')
    })

    it('clears each set to what filters nothing', () => {
        expect(clear_sets([view, rigs, size])).toBe('view = "all"; rigs = []')
    })

    it('tells a list that filters itself once, however many sets were cleared', () => {
        expect(clear_sets([{ ...view, change: 'reload()' }, { ...rigs, change: 'reload()' }])).toBe('view = "all"; rigs = []; reload()')
    })

    it('opens with what the address picked', () => {
        expect(picked_on_load({ ...rigs, picked: ['b'] })).toEqual(['b'])
        expect(picked_on_load({ ...view, picked: 'staging' })).toEqual(['staging'])
        expect(picked_on_load({ ...view, picked: 'all' })).toEqual([])
    })
})
