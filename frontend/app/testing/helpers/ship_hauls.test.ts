import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import { booked, booked_arrived, booked_late, booked_moving, booked_wrong_price, run_loading, run_waiting, TODAY } from '../../rust/fixtures/features/freight-ships'
import { booking_steps, booking_title, contract_problem, first_name, offer_days, offer_steps, run_row_state, short_isk, time_in_alliance } from '@helpers/ship_hauls'
import { useTranslations } from '@i18n/utils'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

const t = useTranslations('en')
const labels = (steps: { label: string, state: string }[]) => steps.map((step) => `${step.state}: ${step.label}`)

describe('a booking', () => {
    it('says what to do now', () => {
        expect(booking_title(booked, t)).toBe('Send your contract')
        expect(booking_title(booked_wrong_price, t)).toBe('Send your contract again')
        expect(booking_title(booked_moving, t)).toBe('Your ships to Huola')
        expect(booking_title(booked_late, t)).toBe('Your ships are 2 days late')
        expect(booking_title({ ...booked_late, days_late: 1 }, t)).toBe('Your ships are 1 day late')
        expect(booking_title(booked_arrived, t)).toBe('Your ships are in Huola')
    })

    it('gives days and never a time', () => {
        expect(labels(booking_steps(booked, t, 'en', TODAY))).toEqual([
            'now: Send by Sat 26 Dec', 'todo: Maeve accepts', 'todo: Leaves Sun 27 Dec', 'todo: Accept in Huola',
        ])
        expect(labels(booking_steps(booked_moving, t, 'en', TODAY))[2]).toBe('now: Leaves Sun 27 Dec')
        expect(labels(booking_steps(booked_moving, t, 'en', '2026-12-28'))[2]).toBe('now: Due Wed 30 Dec')
        expect(labels(booking_steps(booked_arrived, t, 'en', '2026-12-28'))).toEqual([
            'done: Contract sent', 'done: Maeve has them', 'done: Moved to Huola', 'now: Accept in Huola',
        ])
    })

    it.each([
        ['ships', 'Rifter', 'The contract holds Rifter. Arna booked Bhaalgorn, Machariel.'],
        ['price', '5,000,000', 'The contract asks 5,000,000 ISK. It should ask 0.'],
        ['cargo', 'Tritanium', 'The cargo holds Tritanium. Only ammo, modules and boosters can go.'],
        ['wants', '3 x Tritanium', 'The contract asks for 3 x Tritanium. It should ask for nothing.'],
        ['place', 'Amamake', 'The contract isn’t in Amamake.'],
        ['value', '', 'What is inside puts the hauler over the 2B limit.'],
        ['', '', ''],
    ])('says why a contract is wrong: %s', (problem, problem_detail, text) => {
        expect(contract_problem({ ...booked, problem, problem_detail }, t, '2B')).toBe(text)
    })
})

describe('a run', () => {
    it('tells the hauler what each contract needs', () => {
        expect(run_loading.bookings.map((booking) => run_row_state(booking, false))).toEqual(['on_board', 'accept', 'dont_accept', 'not_sent'])
        const [aboard, sent] = run_loading.bookings
        expect(run_row_state({ ...sent, contract_checked: false }, false)).toBe('reading')
        expect(run_row_state(aboard, true)).toBe('to_deliver')
        expect(run_row_state({ ...aboard, status: 'returned' }, true)).toBe('to_accept')
        expect(run_row_state({ ...aboard, status: 'delivered' }, true)).toBe('delivered')
    })

    it('waits for the freight check first', () => {
        expect(labels(offer_steps(run_waiting, t, 'en'))).toEqual([
            'done: Offered', 'now: Freight checks you', 'todo: Pilots book you', 'todo: Leaves Sun 27 Dec',
        ])
    })

    it('leaves from tomorrow, for two weeks, across a new year', () => {
        const days = offer_days(TODAY)
        expect([days[0], days.at(-1), days.length]).toEqual(['2026-12-24', '2027-01-06', 14])
    })
})

it('shortens names, amounts and time', () => {
    expect(first_name(' Sigrun Dahl')).toBe('Sigrun')
    expect([2e9, 1.98e9, 300e6, 95_400_000, 1200].map(short_isk)).toEqual(['2B', '1.98B', '300M', '95.4M', '1.2K'].map((isk) => `${isk}\u00a0ISK`))
    expect([1, 12, 150, 440, 800].map((days) => time_in_alliance(days, t))).toEqual(['1 day', '12 days', '5 months', '1 year', '2 years'])
})
