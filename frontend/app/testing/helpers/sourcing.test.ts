import { afterAll, beforeAll, describe, expect, test, vi } from 'vitest'

import { i18n } from '@helpers/i18n'
import { claim_problem, claim_status, claimant_status, isk, posted_due, read_posting, why_text } from '@helpers/sourcing'
import { buying, contract_up, not_started, paid, part_delivered, posted, recommended, waiting, wrong_price } from '../../rust/fixtures/features/sourcing'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const { t } = i18n(new URL('https://my.minmatar.org/market/fitting_orders/sourcing/'))

test('ISK is short, with three digits', () => {
    expect([5_100_000, 38_600_000, 158_000_000, 1_160_000_000, 999_900_000, 0].map(isk)).toEqual(['5.1M', '38.6M', '158M', '1.16B', '1B', '0'].map((text) => `${text}\u00a0ISK`))
})

test('a part says what happened most', () => {
    expect(why_text(recommended[0], t)).toBe('Spiked in 3 of 7 orders')
    expect(why_text(recommended[1], t)).toBe('Substituted in 5 of 6 orders')
})

test('a claim says its next date, or how it ended', () => {
    expect([waiting, buying, contract_up, paid, not_started].map((claim) => claim_status(claim, t, 'en'))).toEqual([
        'Buy order up by Sun 27 Dec', 'Deliver by 6 Jan 2027', 'Contract received', 'Paid Mon 21 Dec', 'Ended, no buy order in time',
    ])
})

test('a wrong contract says what to change, for what is left', () => {
    expect(claim_problem(buying, t)).toBe('')
    expect(claim_problem(wrong_price, t)).toBe('Your contract asks too much. 60 pay 401,670,000 ISK.')
    expect(claim_problem({ ...part_delivered, problem: 'amount' }, t)).toBe('Your contract holds more than the 40 left.')
})

describe('what is posted', () => {
    test('a claimant delivered, is due, or has a buy order to put up', () => {
        expect(posted[0].claims.map((claim) => claimant_status(claim, t, 'en'))).toEqual(['Delivered 10', 'Due 6 Jan 2027', 'Buy order up by Sun 27 Dec'])
    })

    test('several dates show the next one', () => {
        expect(posted_due(posted, t, 'en')).toEqual({ label: 'Due', day: '6 Jan 2027' })
        expect(posted_due([posted[0], { ...posted[1], due_at: '2027-01-02T23:00:00Z' }], t, 'en')).toEqual({ label: 'Next due', day: '2 Jan 2027' })
    })
})

test('a posting is read from its amounts, and anything else is dropped', () => {
    const form = new FormData()
    for (const [name, value] of [['action', 'post'], ['item_501', '30'], ['item_502', '0'], ['item_503', '1.5'], ['item_x', '4'], ['item_504', '']])
        form.append(name, value)
    expect(read_posting(form)).toEqual([{ type_id: 501, quantity: 30 }])
})
