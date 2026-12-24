/** What the Ships tab says about a haul: its title, steps and problems. */
import type { MyShipBooking, ShipBooking, ShipRun } from '@dtypes/api.minmatar.org'
import type { useTranslations } from '@i18n/utils'
import { eve_day_short } from '@helpers/date'
import { t_key } from '@helpers/i18n'

type Translate = ReturnType<typeof useTranslations>

export type HaulStepState = 'done' | 'now' | 'todo'
export interface HaulStep {
    label:  string;
    state:  HaulStepState;
    /** Under the label, beside it on a phone: the day of the step. */
    note?:  string;
}

/** "Sun, Dec 27", the EVE day. */
export const haul_day = (iso: string, lang: string): string => eve_day_short(lang, `${iso}T00:00:00Z`, { weekday: true })

/** What pilots call each other in a sentence: "Sigrun" for "Sigrun Dahl". */
export const first_name = (name: string): string => name.trim().split(/\s+/)[0] ?? name

const steps = (labels: string[], now: number): HaulStep[] =>
    labels.map((label, index) => ({ label, state: index < now ? 'done' : index === now ? 'now' : 'todo' }))

const STEP_OF: Record<string, number> = { booked: 0, sent: 1, on_board: 2, returned: 3 }

/** The four steps of a booking: send, accepted, leaves, accept there. */
export function booking_steps(booking: MyShipBooking, t: Translate, lang: string, today: string): HaulStep[] {
    const place = booking.destination.name
    const hauler = first_name(booking.hauler_name)
    const now = STEP_OF[booking.status] ?? 0
    const left = booking.leaves_on < today
    const moving = booking.status === 'returned'
        ? t('ships_tab.step.moved').replace('~PLACE', place)
        : left && now === 2
            ? t('ships_tab.step.due').replace('~DAY', haul_day(booking.due_on, lang))
            : t('ships_tab.step.leaves').replace('~DAY', haul_day(booking.leaves_on, lang))
    return steps([
        now === 0 ? t('ships_tab.step.send_by').replace('~DAY', haul_day(booking.send_by, lang)) : t('ships_tab.step.sent'),
        (now > 1 ? t('ships_tab.step.has_them') : t('ships_tab.step.accepts')).replace('~NAME', hauler),
        moving,
        t('ships_tab.step.accept_there').replace('~PLACE', place),
    ], now)
}

/** The steps of an offer a freight manager hasn't checked yet. */
export const offer_steps = (run: ShipRun, t: Translate, lang: string): HaulStep[] =>
    steps([
        t('ships_tab.step.offered'),
        t('ships_tab.step.checks'),
        t('ships_tab.step.pilots_book'),
        t('ships_tab.step.leaves').replace('~DAY', haul_day(run.leaves_on, lang)),
    ], 1)

/** The verdict: what to do now, or what is wrong. */
export function booking_title(booking: MyShipBooking, t: Translate): string {
    const place = booking.destination.name
    if (booking.status === 'booked')
        return t('ships_tab.title.send')
    if (booking.status === 'sent' && booking.problem)
        return t('ships_tab.title.send_again')
    if (booking.status === 'returned')
        return t('ships_tab.title.arrived').replace('~PLACE', place)
    if (booking.days_late > 0)
        return t(booking.days_late === 1 ? 'ships_tab.title.late_one' : 'ships_tab.title.late').replace('~DAYS', String(booking.days_late))
    return t('ships_tab.title.moving').replace('~PLACE', place)
}

/** Why the hauler shouldn't accept this contract; "" when it is fine. */
export function contract_problem(booking: ShipBooking, t: Translate, limit_text = ''): string {
    if (!booking.problem)
        return ''
    return t(t_key('ships_tab.problem.', booking.problem))
        .replace('~HOLDS', booking.problem_detail)
        .replace('~BOOKED', booking.ships.map((ship) => ship.name).join(', '))
        .replace('~NAME', first_name(booking.character_name))
        .replace('~LIMIT', limit_text)
}

export type RunRowState = 'on_board' | 'accept' | 'dont_accept' | 'reading' | 'not_sent' | 'to_deliver' | 'to_accept' | 'delivered'

/** What a pilot's row on the hauler's run says. */
export function run_row_state(booking: ShipBooking, arrived: boolean): RunRowState {
    if (booking.status === 'delivered')
        return 'delivered'
    if (booking.status === 'returned')
        return 'to_accept'
    if (booking.status === 'on_board')
        return arrived ? 'to_deliver' : 'on_board'
    if (booking.status === 'sent')
        return booking.problem ? 'dont_accept' : booking.contract_checked ? 'accept' : 'reading'
    return 'not_sent'
}

/** The days a hauler can pick: from tomorrow, for two weeks. */
export function offer_days(today: string, count = 14): string[] {
    const start = new Date(`${today}T00:00:00Z`).getTime()
    return Array.from({ length: count }, (_, index) => new Date(start + (index + 1) * 86_400_000).toISOString().slice(0, 10))
}

/** "2 years", "5 months" or "12 days" in the alliance. */
export function time_in_alliance(days: number, t: Translate): string {
    const [count, unit] = days >= 365 ? [Math.floor(days / 365), 'years'] : days >= 60 ? [Math.floor(days / 30), 'months'] : [days, 'days']
    const key = count === 1 ? unit.slice(0, -1) : unit
    return `${count} ${t(t_key('ships_tab.unit.', key))}`
}

/** "2B", "1.98B", "300M": the short ISK amounts of the Ships tab. */
export const short_isk = (value: number): string =>
    value >= 1e9 ? `${Number((value / 1e9).toFixed(2))}B` : value >= 1e6 ? `${Math.round(value / 1e6)}M` : value.toLocaleString('en-US')
