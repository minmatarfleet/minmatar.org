import { describe, expect, it } from 'vitest'
import { existsSync } from 'node:fs'
import Database from 'better-sqlite3'

import sde_fixture from './fixtures/sde_ship_groups.json'
import {
    SHIP_GROUPS,
    SHIP_GROUP_NAMES,
    SHIP_SIZES,
    ship_size_icon,
    ship_group_index,
    ship_size_rank,
    is_capital_group,
} from '@helpers/ship_groups'

// The lists ship_groups.ts replaced, restricted to names that exist in the SDE.
// (They also carried names no SDE group has: 'Logistics Crusiers', 'Recon Ship',
// 'Battlecruiser', 'Capital', 'Super Capital', 'Super Carrier', 'Command
// Carrier', 'Mining Frigate', 'Industrial', 'Transport Ship', 'Jump Freighters',
// 'Unclassified', and SHIP_WEIGHT keys 'Supercapital', 'Supercarrier' (sic, it
// matched), 'Miningfrigate', 'Miningbarge', 'Industrialcommand'.)
const LEGACY_SORTED_REAL = [
    'Frigate', 'Electronic Attack Ship', 'Assault Frigate', 'Logistics Frigate', 'Covert Ops',
    'Stealth Bomber', 'Interceptor', 'Destroyer', 'Interdictor', 'Command Destroyer',
    'Tactical Destroyer', 'Cruiser', 'Heavy Assault Cruiser', 'Heavy Interdiction Cruiser',
    'Logistics', 'Strategic Cruiser', 'Force Recon Ship', 'Combat Recon Ship',
    'Combat Battlecruiser', 'Attack Battlecruiser', 'Command Ship', 'Battleship', 'Marauder',
    'Black Ops', 'Dreadnought', 'Lancer Dreadnought', 'Carrier', 'Force Auxiliary', 'Titan',
    'Expedition Frigate', 'Mining Barge', 'Freighter', 'Industrial Command Ship',
]

const LEGACY_HULL_SIZES_REAL: string[][] = [
    ['Frigate', 'Electronic Attack Ship', 'Assault Frigate', 'Logistics Frigate', 'Covert Ops', 'Stealth Bomber', 'Interceptor', 'Expedition Frigate'],
    ['Destroyer', 'Interdictor', 'Command Destroyer', 'Tactical Destroyer'],
    ['Cruiser', 'Heavy Assault Cruiser', 'Heavy Interdiction Cruiser', 'Logistics', 'Strategic Cruiser', 'Force Recon Ship', 'Combat Recon Ship', 'Mining Barge'],
    ['Combat Battlecruiser', 'Attack Battlecruiser', 'Command Ship'],
    ['Battleship', 'Marauder', 'Black Ops'],
    ['Dreadnought', 'Lancer Dreadnought', 'Carrier', 'Force Auxiliary', 'Freighter', 'Industrial Command Ship'],
    ['Titan'],
]

const LEGACY_CAPITALS_REAL = [
    'Dreadnought', 'Lancer Dreadnought', 'Carrier', 'Force Auxiliary', 'Supercarrier', 'Titan',
    'Capital Industrial Ship', 'Freighter', 'Jump Freighter',
]

const SDE_PATHS = ['src/data/sde-3857798.sqlite', 'src/data/sde-3409592.sqlite', 'src/data/sde-3316380.sqlite']

describe('ship group table', () => {
    it('only uses group names that exist in the SDE', () => {
        const known = new Set(sde_fixture.groups)
        expect(SHIP_GROUP_NAMES.filter(name => !known.has(name))).toEqual([])
        expect(new Set(SHIP_GROUP_NAMES).size).toBe(SHIP_GROUP_NAMES.length)
    })

    it('covers every published SDE ship group', () => {
        const listed = new Set(SHIP_GROUP_NAMES)
        expect(sde_fixture.groups.filter(name => !listed.has(name))).toEqual([])
    })

    it.runIf(SDE_PATHS.some(path => existsSync(path)))('matches the local SDE snapshot', () => {
        const path = SDE_PATHS.find(candidate => existsSync(candidate)) as string
        const db = new Database(path, { readonly: true, fileMustExist: true })
        const rows = db.prepare('SELECT groupName FROM invGroups WHERE categoryID = 6 AND published = 1').all() as { groupName: string }[]
        db.close()
        const sde = new Set(rows.map(row => row.groupName))
        expect(SHIP_GROUP_NAMES.filter(name => !sde.has(name))).toEqual([])
    })

    it('gives every group an existing icon', () => {
        for (const entry of SHIP_GROUPS) {
            if (entry.icon)
                expect(existsSync(`public/images/icons/ships/${entry.icon}`), entry.icon).toBe(true)
        }
    })
})

describe('parity with the hand-copied lists it replaced', () => {
    it('keeps the list order for groups the old list knew', () => {
        const kept = SHIP_GROUP_NAMES.filter(name => LEGACY_SORTED_REAL.includes(name))
        expect(kept).toEqual(LEGACY_SORTED_REAL)
    })

    it('keeps the doctrine size bucket and in-bucket order for groups the old table knew', () => {
        LEGACY_HULL_SIZES_REAL.forEach((groups, size) => {
            for (const name of groups)
                expect(ship_size_rank(name), name).toBe(size)
            const by_list_order = [...groups].sort((a, b) => ship_group_index(a) - ship_group_index(b))
            expect(by_list_order).toEqual(groups)
        })
    })

    it('keeps the capital set for real groups', () => {
        expect(SHIP_GROUP_NAMES.filter(is_capital_group).sort()).toEqual([...LEGACY_CAPITALS_REAL].sort())
    })

    it('has an icon for every size', () => {
        expect(ship_size_icon('frigate')).toBe('Isis_frigate.png')
        for (const size of SHIP_SIZES) expect(ship_size_icon(size), size).toMatch(/^Isis_\w+\.png$/)
    })

    it('sorts unknown groups first, as indexOf did', () => {
        expect(ship_group_index('Not A Group')).toBe(-1)
    })
})

