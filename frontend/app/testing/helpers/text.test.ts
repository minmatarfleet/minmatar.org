import { describe, expect, it } from 'vitest'

import { ui } from '@i18n/ui'
import { counted, fill } from '@helpers/text'

const t = (key: string) => (ui.en as Record<string, string>)[key] ?? key

describe('filling sentences', () => {
    it('fills in every name, wherever it stands', () => {
        expect(fill('{a} and {b}, then {a}', { a: 'one', b: 2 })).toBe('one and 2, then one')
    })

    it('uses the singular for one, and groups large counts', () => {
        expect(counted(t, 'seeding.orders.days_left', 1)).toBe('1 day left')
        expect(counted(t, 'seeding.orders.days_left', 1200)).toBe('1,200 days left')
    })
})
