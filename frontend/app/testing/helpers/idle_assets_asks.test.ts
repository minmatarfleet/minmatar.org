import { expect, test, vi } from 'vitest'

import { answer_text, ask_stagings, ask_words, needed_item_rows, pile_key, read_pile_key, ticked_pilots, used_text } from '@helpers/idle_assets'
import { useTranslations } from '@i18n/utils'
import { answered_pilots, idle_pilots, lasers_ask, needed_items, revelation_ask, stagings } from '../../rust/fixtures/features/idle_assets'

const t = useTranslations('en')
// A date of this year has no year.
vi.setSystemTime('2026-12-24T12:00:00Z')

test('what our orders need of an item, and who has it', () => {
    expect(needed_item_rows(needed_items, t)[0].cells.map((cell) => cell.value)).toEqual(['600', '800', '2.4B\u00a0ISK'])
})

test('a pile’s key reads back, and anything else is nothing', () => {
    expect(read_pile_key(pile_key(idle_pilots[0]))).toEqual({ user_id: 1, type_id: 19720, location_id: 1022167642190 })
    for (const value of ['', '1:2', '1:2:x', '1:2:3:4', '-1:2:3', '1:2:0']) expect(read_pile_key(value)).toBeNull()
})

test('the first pilots are ticked until somebody has been asked, items until orders have enough', () => {
    expect(ticked_pilots(idle_pilots)).toHaveLength(4)
    expect(ticked_pilots(idle_pilots, 7)).toHaveLength(2)
    expect(ticked_pilots(answered_pilots)).toEqual([])
})

test('answers and last uses in words', () => {
    expect(answered_pilots.map((pilot) => answer_text(pilot, t))).toEqual(['Moving them', 'Selling them', 'Keeping them there', 'Asked', ''])
    expect(answer_text({ ...answered_pilots[0], count: 1 }, t)).toBe('Moving it')
    expect([0, 1].map((index) => used_text(idle_pilots[index].last_used, t, 'en'))).toEqual(['Never used', 'Last used Thu 2 Jul'])
})

test('a ship isn’t asked to where it already is', () => {
    // Another station in the staging's system is there too.
    const there = { ...idle_pilots[0], system_name: stagings[0].name }
    const away = { ...idle_pilots[1], system_name: 'Hek' }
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
