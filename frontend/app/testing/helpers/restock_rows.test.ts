import { describe, expect, it } from 'vitest'

import { ui } from '@i18n/ui'
import { counted, listed_at, runs_out_in, runs_out_line, used_on, weekly_range } from '@helpers/restock_rows'

const t = (key: string) => (ui.en as Record<string, string>)[key] ?? key

describe('restock rows', () => {
    it('gives the slowest and busiest week, or one number when they match', () => {
        expect(weekly_range(t, { slow_week: 742, busy_week: 1714 })).toBe('742 to 1,714')
        expect(weekly_range(t, { slow_week: 9, busy_week: 9 })).toBe('9')
    })

    it('says when the stock runs out', () => {
        expect(runs_out_in(t, { listed: 670, days_left: 6 })).toBe('6 days')
        expect(runs_out_in(t, { listed: 75, days_left: 1 })).toBe('1 day')
        expect(runs_out_in(t, { listed: 13, days_left: 0 })).toBe('Today')
        expect(runs_out_in(t, { listed: 0, days_left: 0 })).toBe('Sold out')
        expect(runs_out_in(t, { listed: 5, days_left: null })).toBe('No sales')
    })

    it('says it again for the phone line', () => {
        expect(runs_out_line(t, { listed: 670, days_left: 6 })).toBe('6 days left')
        expect(runs_out_line(t, { listed: 75, days_left: 1 })).toBe('1 day left')
        expect(runs_out_line(t, { listed: 13, days_left: 0 })).toBe('runs out today')
        expect(runs_out_line(t, { listed: 0, days_left: 0 })).toBe('sold out')
        expect(runs_out_line(t, { listed: 5, days_left: null })).toBe('no sales')
    })

    it('compares the cheapest listing with Jita', () => {
        expect(listed_at(t, { listed: 13, times_jita: 7 })).toBe('7.0x Jita')
        expect(listed_at(t, { listed: 10, times_jita: 8872.6 })).toBe('8,873x Jita')
        expect(listed_at(t, { listed: 0, times_jita: null })).toBe('Not listed')
        expect(listed_at(t, { listed: 3, times_jita: null })).toBe('—')
    })

    it('names the first fits without their tag, then counts the rest', () => {
        expect(used_on(t, ['[FL33T] Archon', '[FL33T] Buffer Apostle'])).toBe('Archon, Buffer Apostle')
        expect(used_on(t, ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', '[FL33T] H'])).toBe('A, B, C, D, E, F and 2 more')
    })

    it('counts one and many', () => {
        expect(counted(t, 'market_ops.items.lead', 1, { market: 'Amamake' })).toMatch(/^Amamake is running low on 1 item\./)
        expect(counted(t, 'market_ops.items.lead', 17, { market: 'Amamake' })).toMatch(/^Amamake is running low on 17 items\./)
    })
})
