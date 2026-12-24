// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', () => client)

import {
    add_asset_organizer,
    answer_asset_ask,
    ask_for_assets,
    get_asset_organizers,
    get_assets_access,
    remove_asset_organizer,
} from '@helpers/api.minmatar.org/idle_assets'
import { load_others, load_pilots } from '@helpers/assets_others'
import {
    answer_text,
    ask_stagings,
    ask_words,
    asset_view,
    capital_rows,
    doctrine_ship_rows,
    flown_text,
    needed_item_rows,
    pile_key,
    read_pile_key,
    ticked_pilots,
} from '@helpers/idle_assets'
import {
    answered_pilots,
    capital_pilots,
    far_doctrine_ships,
    idle_capitals,
    lasers_ask,
    needed_items,
    revelation_ask,
    stagings,
} from '../../rust/fixtures/features/idle_assets'
import { useTranslations } from '@i18n/utils'

const t = useTranslations('en')
const calls = () => client.api_request.mock.calls.map(([url]) => url.split('/api/idle-assets')[1])
beforeEach(() => client.api_request.mockReset())

test('each tab reads its own list, and only a corporation’s capitals come with their pilots', async () => {
    await load_others('token', 'alliance', 'capitals')
    await load_others('token', 'corporation', 'capitals')
    await load_others('token', 'corporation', 'doctrine-ships')
    await load_others('token', 'alliance', 'items')
    expect(calls()).toEqual(['/alliance/capitals', '/corporation/capitals', '/corporation/capitals/pilots', '/corporation/doctrine-ships', '/alliance/items'])
})

test('pilots are read by place or by type', async () => {
    await load_pilots('token', 'alliance', 'capitals', 7)
    await load_pilots('token', 'corporation', 'capitals')
    await load_pilots('token', 'alliance', 'doctrine-ships', 644)
    await load_pilots('token', 'alliance', 'items', 3057)
    expect(calls()).toEqual(['/alliance/capitals/pilots?location_id=7', '/corporation/capitals/pilots', '/alliance/doctrine-ships/644/pilots', '/alliance/items/3057/pilots'])
})

test('asks, answers and organizers send what was picked', async () => {
    const ask = { kind: 'ship' as const, pilots: [{ user_id: 1, type_id: 2, location_id: 3 }], to_location_id: 4, note: '' }
    await get_assets_access('token')
    await ask_for_assets('token', 'alliance', ask)
    await answer_asset_ask('token', 9, 'moving')
    await get_asset_organizers('token')
    await add_asset_organizer('token', 'Mira Tash')
    await remove_asset_organizer('token', 5)
    expect(client.api_request.mock.calls.map(([url, options]) => [url.split('/api/idle-assets')[1], options.method, options.body])).toEqual([
        ['/access', undefined, undefined],
        ['/alliance/asks', 'POST', ask],
        ['/asks/9/answer', 'POST', { answer: 'moving' }],
        ['/organizers', undefined, undefined],
        ['/organizers', 'POST', { pilot_name: 'Mira Tash' }],
        ['/organizers/5', 'DELETE', undefined],
    ])
})

test('an unknown view is capitals', () => {
    expect([asset_view('items'), asset_view('titans'), asset_view(null)]).toEqual(['items', 'capitals', 'capitals'])
})

test('rows leave a nought empty, and a place where all fly doesn’t open', () => {
    const rows = capital_rows(idle_capitals, t)
    expect(rows[2].cells.map((cell) => cell.value)).toEqual(['16', '', '', '14'])
    expect(rows[2].cells.at(-1)?.rest).toBe('of 16')
    expect(rows.at(-1)).toMatchObject({ name: 'Dal', opens: false })
    expect(capital_rows({ ...idle_capitals, sees_supers: true }, t)[0].cells).toHaveLength(5)
    expect(doctrine_ship_rows(far_doctrine_ships, t)[1].cells.map(({ label, value }) => [label, value])).toEqual([['Amamake', '60'], ['Siseide', ''], ['Elsewhere', '50']])
    expect(needed_item_rows(needed_items, t)[0].cells.map((cell) => cell.value)).toEqual(['600', '800', '2.4B'])
})

test('a pile’s key reads back, and anything else is nothing', () => {
    expect(read_pile_key(pile_key(capital_pilots[0]))).toEqual({ user_id: 1, type_id: 19720, location_id: 1022167642190 })
    for (const value of ['', '1:2', '1:2:x', '1:2:3:4', '-1:2:3', '1:2:0']) expect(read_pile_key(value)).toBeNull()
})

test('the first pilots are ticked until somebody has been asked, items until orders have enough', () => {
    expect(ticked_pilots(capital_pilots)).toHaveLength(4)
    expect(ticked_pilots(capital_pilots, 7)).toHaveLength(2)
    expect(ticked_pilots(answered_pilots)).toEqual([])
})

test('answers and last flights in words', () => {
    expect(answered_pilots.map((pilot) => answer_text(pilot, t))).toEqual(['Moving them', 'Selling them', 'Keeping them there', 'Asked', ''])
    expect(answer_text({ ...answered_pilots[0], count: 1 }, t)).toBe('Moving it')
    expect([0, 1].map((index) => flown_text(capital_pilots[index], t, 'en'))).toEqual(['Never flown with us', 'Flown Jul 2'])
})

test('a ship isn’t asked to where it already is', () => {
    // Another station in the staging's system is there too.
    const there = { ...capital_pilots[0], system_name: stagings[0].name }
    const away = { ...capital_pilots[1], system_name: 'Hek' }
    expect(ask_stagings(stagings, [there])).toEqual([stagings[1]])
    expect(ask_stagings(stagings, [there, away])).toHaveLength(2)
    expect(ticked_pilots([there, away], undefined, stagings[0].name)).toEqual([pile_key(away)])
})

test('what a pilot is asked', () => {
    expect(ask_words(revelation_ask, t).answers.map(({ value }) => value)).toEqual(['moving', 'selling', 'keeping'])
    expect(ask_words(lasers_ask, t)).toEqual({
        title: 'Can you sell us your 210 Mega Pulse Laser II?',
        answers: [{ value: 'selling', label: 'I’ll sell them' }, { value: 'keeping', label: 'Keep them in Frarn' }],
    })
    expect(ask_words({ ...revelation_ask, to_system: null, from_system: null }, t).title).toBe('Can you bring your Revelation to staging?')
})
