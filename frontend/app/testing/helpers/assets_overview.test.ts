// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', () => client)

import { get_asset_ships, get_ships_to_ask } from '@helpers/api.minmatar.org/idle_assets'
import {
    assets_path,
    assets_tab,
    by_character,
    character_role,
    characters_without,
    group_options,
    group_row,
    load_assets,
    partial_params,
    read_assets_query,
    reason_path,
    ship_reason,
} from '@helpers/assets_overview'
import { useTranslations } from '@i18n/utils'
import { alliance_overview, hull_ships, my_overview, pilot_ships } from '../../rust/fixtures/features/idle_assets'

const t = useTranslations('en')
const read = (tab: 'mine' | 'corporation' | 'alliance', params = '') => read_assets_query(tab, new URLSearchParams(params))
const calls = () => client.api_request.mock.calls.map(([url]) => url.split('/api/idle-assets')[1])
beforeEach(() => client.api_request.mockReset())
// A date of this year has no year.
vi.setSystemTime('2026-12-24T12:00:00Z')

test('an address picks the grouping, reason and search, and anything unknown is the default', () => {
    expect(read('mine')).toMatchObject({ by: 'character', reason: undefined, find: '' })
    expect(read('mine', 'by=corporation&reason=ugly&view=items&corporation=5')).toMatchObject({ by: 'character', reason: undefined, items: false, corporation: undefined })
    expect(read('corporation', 'by=place&reason=never_used&find=%20dread%20')).toMatchObject({ by: 'place', reason: 'never_used', find: 'dread' })
    expect(read('alliance', 'corporation=5&by=corporation')).toMatchObject({ by: 'pilot', corporation: 5 })
    expect([assets_tab('alliance'), assets_tab('settings'), assets_tab(null)]).toEqual(['alliance', 'mine', 'mine'])
})

test('a list’s address reads back, without what goes without saying', () => {
    expect(assets_path(read('mine'))).toBe('/assets/')
    expect(assets_path(read('alliance', 'by=corporation'))).toBe('/assets/alliance/')
    const query = read('alliance', 'corporation=5&by=ship&reason=cannot_fly&find=naga')
    expect(assets_path(query)).toBe('/assets/alliance/?corporation=5&by=ship&reason=cannot_fly&find=naga')
    expect(read('alliance', assets_path(query).split('?')[1])).toEqual(query)
    expect(partial_params(read('mine'), { key: 7 })).toBe('tab=mine&key=7')
})

test('a reason keeps the search and the groups, except the ships to bring on Mine', () => {
    expect(reason_path(read('mine', 'by=place&find=hek'), 'never_used')).toBe('/assets/?by=place&reason=never_used&find=hek')
    expect(reason_path(read('mine', 'by=place&find=hek'), 'wrong_place')).toBe('/assets/?reason=wrong_place')
    expect(reason_path(read('mine', 'reason=wrong_place&find=hek'))).toBe('/assets/')
    expect(reason_path(read('alliance', 'by=place&find=hek'), 'wrong_place')).toBe('/assets/alliance/?by=place&reason=wrong_place&find=hek')
})

test('one corporation isn’t grouped by corporation', () => {
    expect(group_options({ tab: 'alliance' })).toContain('corporation')
    expect(group_options({ tab: 'alliance', corporation: 5 })).toEqual(['pilot', 'place', 'ship'])
})

test('each tab reads its own list, and only Mine what somebody waits for', async () => {
    await load_assets('token', read('mine', 'by=place'))
    await load_assets('token', read('alliance', 'corporation=5&reason=never_used'))
    await load_assets('token', read('corporation', 'view=items'))
    expect(calls()).toEqual([
        expect.stringMatching(/^\/mine\/overview\?.*by=place/),
        '/mine',
        expect.stringMatching(/^\/alliance\/overview\?(?=.*reason=never_used)(?=.*corporation_id=5)/),
        '/corporation/items',
    ])
})

test('an open line and its ask take the list’s search along', async () => {
    const query = read('corporation', 'by=ship&find=naga')
    await get_asset_ships('token', query, 644)
    await get_ships_to_ask('token', query, 644)
    expect(calls()).toEqual([
        expect.stringMatching(/^\/corporation\/ships\?(?=.*by=ship)(?=.*key=644)(?=.*find=naga)/),
        expect.stringMatching(/^\/corporation\/ships\/ask\?(?=.*by=ship)(?=.*key=644)(?=.*find=naga)/),
    ])
})

test('a corporation’s line leads to its pilots and keeps the search', () => {
    const row = group_row(alliance_overview.groups[0], read('alliance', 'find=naga'), t)
    expect(row).toMatchObject({ name: 'Rattini Tribe', detail: '180 pilots', href: '/assets/alliance/?corporation=98681714&find=naga' })
    expect(group_row({ ...alliance_overview.groups[0], name: '' }, read('alliance'), t).name).not.toBe('')
})

test('other lines open, with a face for a person', () => {
    const [mira] = my_overview.groups
    expect(group_row(mira, read('mine'), t)).toMatchObject({ name: 'Mira Tash', detail: 'Rattini Tribe', picture: { face: true } })
    expect(group_row(mira, read('mine'), t).href).toBeUndefined()
    expect(group_row({ ...mira, name: '' }, read('mine', 'by=place'), t).name).toBe('A structure we can’t read')
    expect(group_row(mira, read('mine', 'by=ship'), t).picture?.face).toBe(false)
})

test('a pilot’s line names the corporation only where there are more', () => {
    const [mira] = my_overview.groups
    expect(group_row(mira, read('corporation'), t).detail).toBe('')
    expect(group_row({ ...mira, characters: 3 }, read('corporation'), t).detail).toBe('3 characters')
    expect(group_row(mira, read('corporation'), t, 2).detail).toBe('Rattini Tribe')
})

test('whose a character is', () => {
    expect(hull_ships.map((ship) => character_role(ship, t))).toEqual(['', 'Teo Harrow’s alt'])
    expect(character_role({ ...hull_ships[0], pilot_id: 0 }, t)).toBe('')
})

test('one pilot’s ships under each character, the main first', () => {
    expect(by_character(pilot_ships, t).map(({ name, role, ships }) => [name, role, ships.length])).toEqual([['Mira Tash', 'Main', 2], ['Mira Hauls', 'Alt', 1]])
})

test('why a ship is idle, and when it was used', () => {
    const say = (reason: Parameters<typeof ship_reason>[0]['reason'], last_used: string | null) => Object.values(ship_reason({ reason, last_used }, t, 'en'))
    expect(say('wrong_place', '2026-03-04')).toEqual(['Wrong place', 'Last used Mar 4'])
    expect(say('wrong_place', null)).toEqual(['Wrong place', 'Never used'])
    expect(say('not_used_lately', '2019-03-04')[1]).toBe('Last used Mar 4, 2019')
    expect(say('never_used', null)).toEqual(['Never used', ''])
    expect(say(null, '2026-12-19')).toEqual(['', 'Used Dec 19'])
    expect(say(null, null)).toEqual(['', ''])
})

test('characters without ships show only on the whole list by character', () => {
    expect(characters_without(my_overview, read('mine')).map(({ character_name }) => character_name)).toEqual(['Mira Scouts', 'Mira Trades'])
    for (const params of ['by=place', 'reason=never_used', 'find=x']) expect(characters_without(my_overview, read('mine', params))).toEqual([])
})
