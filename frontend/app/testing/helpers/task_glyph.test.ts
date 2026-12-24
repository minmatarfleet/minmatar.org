import { expect, test } from 'vitest'

import { i18n } from '@helpers/i18n'
import { restock_read_at, task_glyph } from '@helpers/tasks'
import type { TaskItem } from '@dtypes/api.minmatar.org'

const glyph = (rule: string, status = 'open') => task_glyph({ rule, status } as unknown as TaskItem)

test('a restock task has its own picture until it is done', () => {
    // A rule without a picture falls back to the check mark, which reads as done.
    expect(glyph('restock_ships')).not.toBe(glyph('no_such_rule'))
    expect(glyph('restock_ships', 'done')).toBe(glyph('no_such_rule', 'done'))
})

test('hangars read before today show the day', () => {
    const { t } = i18n(new URL('https://my.minmatar.org/tasks/'))
    const now = new Date('2026-12-23T22:00:00Z')
    expect(restock_read_at(t, 'en', '2026-12-23T19:57:00Z', now)).toBe('at 19:57')
    expect(restock_read_at(t, 'en', '2026-12-22T23:05:00Z', now)).toBe('on Tue 22 Dec at 23:05')
})
