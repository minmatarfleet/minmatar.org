import { expect, test } from 'vitest'

import { task_glyph } from '@helpers/tasks'
import type { TaskItem } from '@dtypes/api.minmatar.org'

const glyph = (rule: string, status = 'open') => task_glyph({ rule, status } as unknown as TaskItem)

test('a restock task has its own picture until it is done', () => {
    // A rule without a picture falls back to the check mark, which reads as done.
    expect(glyph('restock_ships')).not.toBe(glyph('no_such_rule'))
    expect(glyph('restock_ships', 'done')).toBe(glyph('no_such_rule', 'done'))
})
