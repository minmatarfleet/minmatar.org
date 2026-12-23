import { describe, expect, it, test } from 'vitest'

import { accept_task, filter_rows, join_title } from '@helpers/associates'
import { useTranslations } from '@i18n/utils'
import type { CorporationObject } from '@dtypes/layout_components'

const t = useTranslations('en')

describe('when a corporation joins', () => {
    const now = new Date('2026-12-23T18:41:00Z')
    it.each([
        ['2026-12-23T23:59:00Z', 'You join today at 23:59'],
        ['2026-12-24T00:00:00Z', 'You join tomorrow at 00:00'],
        ['2026-12-24T18:40:00Z', 'You join tomorrow at 18:40'],
        ['2026-12-23T18:41:00Z', 'You join any minute now'],
        ['2026-12-20T18:41:00Z', 'You join any minute now'],
    ])('%s', (joins_at, title) => {
        expect(join_title(t, 'en', joins_at, now)).toBe(title)
    })

    it('names the day when it is further away', () => {
        expect(join_title(t, 'en', '2026-12-25T18:40:00Z', now)).toMatch(/^You join .*25.* at 18:40$/)
    })
})

test('only an Accept link opens the Accept dialog', () => {
    expect(accept_task('/tasks/?accept=12&corporation=98')).toEqual({ request_id: 12, corporation_id: 98 })
    for (const link of [null, '', '/tasks/', '/tasks/?accept=12', '/tasks/?accept=x&corporation=98', '/tasks/?accept=-1&corporation=98'])
        expect(accept_task(link), String(link)).toBeNull()
})

test('the Associates page filters by size and by the last 30 days', () => {
    const now = new Date('2026-12-23T00:00:00Z')
    const corporation = (corporation_id: number, member_count: number | null, created_at: string | null) =>
        ({ corporation_id, corporation_name: `Corp ${corporation_id}`, member_count, created_at }) as CorporationObject
    const rows = filter_rows([
        corporation(1, 9, '2026-12-22T00:00:00Z'),
        corporation(2, 10, '2026-11-01T00:00:00Z'),
        corporation(3, 49, null),
        corporation(4, 50, null),
        corporation(5, null, null),
        corporation(6, 0, null),
    ], now)
    expect(Object.values(rows).map(({ size }) => size)).toEqual(['small', 'medium', 'medium', 'large', null, 'small'])
    expect(Object.values(rows).map(({ is_new }) => is_new)).toEqual([true, false, false, false, false, false])
    expect(rows[1].name).toBe('corp 1')
})
