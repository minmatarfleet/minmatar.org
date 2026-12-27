import { expect, test } from 'vitest'

import type { ManageChange } from '@dtypes/api.minmatar.org'
import { change_by, change_text, change_value, changes_by_day } from '@helpers/admin_changes'
import { i18n } from '@helpers/i18n'

const { t } = i18n(new URL('https://my.minmatar.org/admin/changes/'))

const field = (old: unknown, now: unknown, texts: [string | null, string | null] = [null, null]) =>
    ({ field: 'x', label: 'days to accept', old, new: now, old_text: texts[0], new_text: texts[1] })
const change = (overrides: Partial<ManageChange> = {}): ManageChange => ({
    id: 1, created_at: '2026-03-14T14:36:00Z', screen: 'freight_routes', title: 'Freight', summary: 'Freight settings changed',
    action: 'changed', changes: [field(3, 7)], user_name: 'Sif Karsk', character_id: 1, can_undo: true, undone: false, assistant: '', approved_by: '', ...overrides,
})

test.each([
    ['small numbers', field(3, 7), '3 → 7'],
    ['round millions are short', field(200000000, 220000000), '200M → 220M'],
    ['a number that short form would round is written out', field(1234567, 1000000), '1,234,567 → 1M'],
    ['decimals sent as text', field('0.75', '0.8'), '0.75 → 0.8'],
    ['billions keep their digits', field(1250000000, 1255000000), '1.25B → 1.255B'],
    ['switches', field(false, true), 'off → on'],
    ['nothing set', field(null, 5), 'none → 5'],
    ['an emptied list', field(['Rens', 'Hek'], []), 'Rens, Hek → none'],
    ['ids use their name', field(4, 9, ['Rens', 'Hek']), 'Rens → Hek'],
    ['a list of names is shown however long it is', field([1], [1, 2], ['Auner VIII - Moon 10 - Factory', 'Auner VIII - Moon 10 - Factory, Gukarla - Hydra Freeport']), 'Auner VIII - Moon 10 - Factory → Auner VIII - Moon 10 - Factory, Gukarla - Hydra Freeport'],
    ['the last name taken off a list', field([1], [], ['Tovi Karsk', '']), 'Tovi Karsk → none'],
    ['long text only says it changed', field('a', 'b'.repeat(200)), 'New text'],
    ['two values that read the same are not shown as a change', field('0.80', '0.8'), 'New text'],
])('%s', (_, row, expected) => {
    expect(change_value(row, t, 'en')).toBe(expected)
})

test('one field goes in the title, several are listed', () => {
    expect(change_text(change(), t, 'en')).toEqual({ what: 'Freight, days to accept', lines: ['3 → 7'] })
    expect(change_text(change({ changes: [field(3, 7), field(1, 2)] }), t, 'en')).toEqual({
        what: 'Freight', lines: ['days to accept: 3 → 7', 'days to accept: 1 → 2'],
    })
})

test('added, removed and summary-only changes say so without values', () => {
    expect(change_text(change({ action: 'added' }), t, 'en')).toEqual({ what: 'Freight', lines: ['Added'] })
    expect(change_text(change({ action: 'removed' }), t, 'en')).toEqual({ what: 'Freight', lines: ['Removed'] })
    expect(change_text(change({ title: '', action: '' }), t, 'en')).toEqual({ what: 'Freight settings changed', lines: [] })
})

test('changes are grouped by EVE day, with a year only on another year', () => {
    const now = new Date('2026-03-14T01:00:00Z')
    const days = changes_by_day([
        change({ created_at: '2026-03-14T00:10:00Z' }),
        change({ created_at: '2026-03-13T23:50:00Z' }),
        change({ created_at: '2026-03-13T00:00:00Z' }),
        change({ created_at: '2026-03-12T12:00:00Z' }),
        change({ created_at: '2025-12-31T12:00:00Z' }),
    ], t, 'en', now)
    expect(days.map((day) => [day.label, day.changes.length])).toEqual([
        ['Today', 1], ['Yesterday', 2], [expect.not.stringContaining('2026'), 1], [expect.stringContaining('2025'), 1],
    ])
})

test('a change made with an assistant names who asked and who approved', () => {
    expect(change_by(change(), t)).toBe('Sif Karsk')
    expect(change_by(change({ assistant: 'Claude' }), t)).toBe('Sif Karsk with Claude')
    expect(change_by(change({ assistant: 'Claude', approved_by: 'Arda Vell' }), t)).toBe('Sif Karsk with Claude, approved by Arda Vell')
})
