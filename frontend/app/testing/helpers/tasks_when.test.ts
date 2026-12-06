import { expect, test } from 'vitest'

import { eve_today, task_date, when_label } from '@helpers/tasks'
import type { TaskItem } from '@dtypes/api.minmatar.org'

// #3458 OPS-9: a due date read "Due Wed 1 Jan" with no year and no cue.
const NOW = new Date('2026-12-06T12:00:00Z')
const t = (key: string) => ({
    'tasks.when.due': 'Due ~DATE',
    'tasks.when.overdue': 'Overdue since ~DATE',
}[key] ?? key)

const task = (due_date: string) => ({ status: 'open', waiting_on: null, due_date, when: 'date' }) as unknown as TaskItem

test('a date in another year shows the year', () => {
    expect(task_date('2020-01-01', 'en', NOW)).toBe('Wed 1 Jan 2020')
})

test('a date this year leaves the year out', () => {
    expect(task_date('2026-12-11', 'en', NOW)).toBe('Fri 11 Dec')
})

test('a due date that has passed reads as overdue', () => {
    expect(when_label(t as never, 'en', task('2026-12-01'), NOW)).toBe('Overdue since Tue 1 Dec')
})

test('a due date today is still due, not overdue', () => {
    expect(when_label(t as never, 'en', task('2026-12-06'), NOW)).toBe('Due Sun 6 Dec')
})

test('eve_today is the UTC date a date input takes', () => {
    expect(eve_today(new Date('2026-12-06T23:30:00Z'))).toBe('2026-12-06')
})
