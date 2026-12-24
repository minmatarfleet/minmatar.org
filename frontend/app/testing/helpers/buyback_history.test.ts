import { describe, expect, it } from 'vitest'

import type { BuybackHistoryRow } from '@dtypes/api.minmatar.org'
import { buyback_history_params, buyback_history_query, finished_with_linked_order } from '@helpers/buyback_history'

const row = (id: number) => ({ id }) as BuybackHistoryRow

describe('buyback history view', () => {
    it('reads the type, page and order of an address', () => {
        expect(buyback_history_params(new URLSearchParams('type=buy&page=3&order=57'))).toEqual({ kind: 'buy', page: 3, order: 57 })
    })

    it.each(['', 'type=ship&page=0&order=-1', 'page=1e9&order=abc', 'page=2.5&order=1%20OR%201'])(
        'falls back to everything on the first page for "%s"',
        (query) => expect(buyback_history_params(new URLSearchParams(query))).toEqual({ kind: '', page: 1, order: null }),
    )

    it('writes only what differs from the default', () => {
        expect(buyback_history_query({ kind: '', page: 1, order: null })).toBe('')
        expect(buyback_history_query({ kind: 'sell', page: 2, order: 5 })).toBe('?type=sell&page=2&order=5')
    })

    it('puts a linked order on top of the first page, but never under Sell', () => {
        const ids = (kind: '' | 'sell' | 'buy', page: number) =>
            finished_with_linked_order([row(1)], row(9), { kind, page }).map(({ id }) => id)
        expect(ids('', 1)).toEqual([9, 1])
        expect(ids('buy', 1)).toEqual([9, 1])
        expect(ids('sell', 1)).toEqual([1])
        expect(ids('', 2)).toEqual([1])
        expect(finished_with_linked_order([row(1)], null, { kind: '', page: 1 })).toHaveLength(1)
    })
})
