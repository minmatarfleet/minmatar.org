import { describe, expect, it } from 'vitest'

import { count_ships, hangar_rows, move_path, needed_contract_fields } from '@helpers/idle_assets'
import { is_noindex_path } from '@helpers/seo'
import { drake_to_bring, hangars, idle_assets, revelation_to_bring } from '../../rust/fixtures/features/idle_assets'

const t = (key: string) => key

describe('assets', () => {
    it('counts ships', () => {
        expect(count_ships('Moros', 1)).toBe('Moros')
        expect(count_ships('Moros', 2)).toBe('2 Moros')
        expect(count_ships('Phoenix', 3)).toBe('3 Phoenixes')
        expect(count_ships('Typhoon', 1200)).toBe('1,200 Typhoons')
    })

    it('sends a capital to the jump planner and the rest to freight', () => {
        expect(move_path(revelation_to_bring)).toBe('/universe/jump-planner/?ship=19720&pilot=2112625428&from=30002512&to=30002537')
        expect(move_path({ ...revelation_to_bring, to_system_id: null })).not.toContain('to=')
        expect(move_path(drake_to_bring)).toBe('/market/freight/calculator/?to=1022167642188&m3=15000&collateral=62000000')
    })

    it('names the station only where two rows would read the same', () => {
        const [hek, dal, unreadable] = hangars
        const other = { ...hek, place: { ...hek.place, location_id: 1, station: 'Second Station' } }
        expect(hangar_rows([hek, dal, unreadable], t, false).map(({ name, detail }) => [name, detail])).toEqual([
            ['Hek', ''], ['Dal', 'assets_page.in_safety'], ['assets_page.unknown_place', ''],
        ])
        expect(hangar_rows([hek, other], t, false).map(({ detail }) => detail)).toEqual(['Boundless Creation Factory', 'Second Station'])
        expect(hangar_rows([hek], t, true)[0].detail).toBe('Boundless Creation Factory')
        expect(hangar_rows([hek], t, true)[0].search).toContain('typhoon')
    })

    it('lists what to put into the contract, with the ISK to copy as a plain number', () => {
        const fields = Object.fromEntries(needed_contract_fields(idle_assets.item_contracts[0], t).map((field) => [field.key, field]))
        expect(fields.isk).toMatchObject({ value: '87,300,000', copy: '87300000' })
        expect(fields.items.value).toBe('18 Heavy Energy Neutralizer II, 25 Ogre II')
        expect(fields.private_to.copy).toBe('Vyra Kell')
    })

    it('keeps every page out of search', () => {
        for (const path of ['/assets/', '/assets/everything/']) expect(is_noindex_path(path)).toBe(true)
    })
})
