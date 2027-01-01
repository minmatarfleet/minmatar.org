import { useTranslations } from '@i18n/utils';
import type { Locales } from '@dtypes/layout_components'
import { semantic_list } from '@helpers/array'
import { number_thousand_separator } from '@helpers/numbers'
import moment from 'moment';

/*
 * One way to write a date, a time and both (docs/frontend-design.md, "Dates, times and ISK"):
 *
 *   eve_day_short       Thu 24 Dec (24 Dec 2025 in another year)    lists, cards, sentences
 *   eve_day_long        24 December 2026                            page titles and reports
 *   eve_time_text       19:00 EVE                                   a time
 *   format_date_time    Thu 24 Dec, 19:00 EVE                       a date with its time
 *
 * All read the date in EVE time (UTC), never in the server's or browser's zone.
 */

type DateLike = Date | string | number

const date_parts = (locale: string, date: Date, options: Intl.DateTimeFormatOptions) => {
    const parts = new Intl.DateTimeFormat(locale, { ...options, timeZone: 'UTC' }).formatToParts(date)
    return (type: string) => parts.find((part) => part.type === type)?.value ?? ''
}

/** "Thu 24 Dec", or "24 Dec 2025" when it isn't this year. "" without a valid date. */
export const eve_day_short = (locale: string, date: DateLike, now: Date = new Date()): string => {
    const day = new Date(date)
    if (Number.isNaN(day.getTime())) return ''
    const part = date_parts(locale, day, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })
    return day.getUTCFullYear() === now.getUTCFullYear() ?
        `${part('weekday')} ${part('day')} ${part('month')}` :
        `${part('day')} ${part('month')} ${part('year')}`
}

/** "24 Dec", where there is no room for the weekday, such as under a bar. */
export const eve_day_month = (locale: string, date: DateLike): string => {
    const part = date_parts(locale, new Date(date), { day: 'numeric', month: 'short' })
    return `${part('day')} ${part('month')}`
}

/** "24 December 2026", for page titles and reports. "" without a valid date. */
export const eve_day_long = (locale: string, date: DateLike): string => {
    const day = new Date(date)
    if (Number.isNaN(day.getTime())) return ''
    const part = date_parts(locale, day, { day: 'numeric', month: 'long', year: 'numeric' })
    return `${part('day')} ${part('month')} ${part('year')}`
}

/** "19:00 EVE". "" without a valid date. */
export const eve_time_text = (date: DateLike): string =>
    Number.isNaN(new Date(date).getTime()) ? '' : `${eve_clock(date)} EVE`

/** "Thu 24 Dec, 19:00 EVE". "" without a valid date. */
export const format_date_time = (locale: string, date: DateLike, now: Date = new Date()): string => {
    const day = eve_day_short(locale, date, now)
    return day && `${day}, ${eve_time_text(date)}`
}

/** EVE (UTC) day key, e.g. 2026-10-17. */
export const eve_day = (date:Date | string | number):string => new Date(date).toISOString().slice(0, 10)

/** HH:MM in EVE time, e.g. 18:05. */
export const eve_clock = (date:Date | string | number):string => new Date(date).toISOString().slice(11, 16)

/** Month and year in EVE time, e.g. "Mar 2026" (word order follows the locale); "" without a valid date. */
export function month_year(iso: string | null | undefined, lang = 'en'): string {
    if (!iso)
        return ''
    const date = new Date(iso)
    if (Number.isNaN(date.getTime()))
        return ''
    return date.toLocaleDateString(lang, { month: 'short', year: 'numeric', timeZone: 'UTC' })
}

export const days_diff_text = (locale:Locales = 'en', from:Date, to:Date):string => {
    const t = useTranslations(locale);
    
    const diff_days = days_diff(from, to)
    
    return `${diff_days} ${diff_days != 1 ? t('days') : t('day')}`
}

export const from_now_diff = (locale:Locales, to:Date):string => {
    return moment(to).fromNow()
}

export const humanize_date_diff = (locale:Locales, from:Date, to:Date):string => {
    const t = useTranslations(locale)
    var from_moment = moment(new Date(from))
    var to_moment = moment(new Date(to))
    const duration = moment.duration(to_moment.diff(from_moment))
    const durations:string[] = []
    
    if (duration.years() > 0)
        durations.push(`${duration.years()} ${duration.years() != 1 ? t('years') : t('year') }`)
    
    if (duration.months() > 0)
        durations.push(`${duration.months()} ${duration.months() != 1 ? t('months') : t('month') }`)
    
    if (duration.days() > 0)
        durations.push(`${duration.days()} ${duration.days() != 1 ? t('days').toLowerCase() : t('day').toLowerCase() }`)

    return semantic_list(locale, durations)
}

export const humanize_date_diff_single = (locale:Locales, from:Date | string, to:Date | string):string => {
    const t = useTranslations(locale)
    var from_moment = moment(new Date(from))
    var to_moment = moment(new Date(to))
    const duration = moment.duration(to_moment.diff(from_moment))
    
    if (duration.years() > 0)
        return `${duration.years()} ${duration.years() != 1 ? t('years') : t('year') }`
    
    if (duration.months() > 0)
        return `${duration.months()} ${duration.months() != 1 ? t('months') : t('month') }`
    
    if (duration.days() > 0)
        return `${duration.days()} ${duration.days() != 1 ? t('days').toLowerCase() : t('day').toLowerCase() }`
    
    if (duration.hours() > 0)
        return `${duration.hours()} ${duration.hours() != 1 ? t('hours').toLowerCase() : t('hour').toLowerCase() }`
    
    if (duration.minutes() > 0)
        return `${duration.minutes()} ${duration.minutes() != 1 ? t('minutes').toLowerCase() : t('minute').toLowerCase() }`
    
    if (duration.seconds() > 0)
        return `${duration.seconds()} ${duration.seconds() != 1 ? t('seconds').toLowerCase() : t('second').toLowerCase() }`

    return t('just_now')
}

export const humanize_duration_seconds = (locale:Locales, seconds:number):string => {
    const t = useTranslations(locale)
    const duration = moment.duration(Math.max(0, seconds), 'seconds')

    if (duration.asYears() >= 1) {
        const years = Math.floor(duration.asYears())
        return `${years} ${years != 1 ? t('years') : t('year')}`
    }

    if (duration.asMonths() >= 1) {
        const months = Math.floor(duration.asMonths())
        return `${months} ${months != 1 ? t('months') : t('month')}`
    }

    if (duration.asDays() >= 1) {
        const days = Math.floor(duration.asDays())
        return `${days} ${days != 1 ? t('days').toLowerCase() : t('day').toLowerCase()}`
    }

    if (duration.asHours() >= 1) {
        const hours = Math.floor(duration.asHours())
        return `${hours} ${hours != 1 ? t('hours').toLowerCase() : t('hour').toLowerCase()}`
    }

    if (duration.asMinutes() >= 1) {
        const minutes = Math.floor(duration.asMinutes())
        return `${minutes} ${minutes != 1 ? t('minutes').toLowerCase() : t('minute').toLowerCase()}`
    }

    const secs = Math.floor(duration.asSeconds())
    if (secs > 0)
        return `${secs} ${secs != 1 ? t('seconds').toLowerCase() : t('second').toLowerCase()}`

    return t('just_now')
}

export const minutes_to = (datetime:Date):number => {
    var from_moment = moment(new Date(datetime))
    var to_moment = moment(new Date())

    return to_moment.diff(from_moment, 'minutes');
}

export const days_diff = (from:Date, to:Date):number => {
    var from_moment = moment(new Date(from))
    var to_moment = moment(new Date(to))

    return to_moment.diff(from_moment, 'days');
}

export const hours_diff = (from:Date | string, to:Date | string):number => {
    var from_moment = moment(new Date(from))
    var to_moment = moment(new Date(to))

    return to_moment.diff(from_moment, 'hours');
}

export const from_to_text = (locale:Locales = 'en', from:Date | string, to:Date | string):string => {
    const t = useTranslations(locale);

    return `${eve_day_short(locale, from)} ${t('to')} ${eve_day_short(locale, to)} (${humanize_date_diff_single(locale, from, to)})`
}

export const from_to_now_text = (locale:Locales = 'en', from:Date):string => {
    const t = useTranslations(locale);
    const to = new Date()
    
    return `${eve_day_short(locale, from)} ${t('to_this_day')} (${days_diff_text(locale, from, to)})`
}

export const generate_timeline = (start_date, end_date) => {
    const dates:Date[] = []
    const step = 10 * 1000 // 10 seconds in milliseconds

    let current_date = new Date(start_date)
    const end = new Date(end_date)

    while (current_date <= end) {
        dates.push(new Date(current_date)) // Add the current date to the array
        current_date = new Date(current_date.getTime() + step) // Increment by 10 seconds
    }

    return dates.map(date => date.toISOString().replace('T', ' ').replace('.000Z', '').replaceAll('-', '.'))
}

export const is_birthday = (date:Date) => {
    const birthdate = new Date(date)
    const today = new Date()

    if (!(birthdate instanceof Date) || birthdate.toString() === 'Invalid Date')
        return false

    const birth_month = birthdate.getMonth()
    const birthday = birthdate.getDate()

    const today_month = today.getMonth()
    const today_day = today.getDate()

    return (birth_month === today_month && birthday === today_day)
}

export const is_seasonal_date = (start_date:string, end_date:string) => {
    const today = new Date()
    const [start_month, start_day] = start_date.split("-").map(Number)
    const [end_month, end_day] = end_date.split("-").map(Number)

    const start = new Date(today.getFullYear(), start_month - 1, start_day)
    const end = new Date(today.getFullYear(), end_month - 1, end_day + 1)

    if (end < start) {
        if (today >= start || today < new Date(today.getFullYear(), end_month - 1, end_day + 1))
            return true
    } else {
        if (today >= start && today < end)
            return true
    }

    return false
}

export const time_diff_text = (locale:Locales = 'en', from:Date, to:Date):string => {
    const t = useTranslations(locale)
    const start = moment(from)
    const end = moment(to)

    const duration = moment.duration(end.diff(start))

    const parts:string[] = []
    const hours = Math.floor(moment.duration(end.diff(start)).asHours())

    if (hours) parts.push(number_thousand_separator(hours, locale) + ` ${t('hour')}` + (hours > 1 ? 's' : ''))
    if (duration.minutes()) parts.push(duration.minutes() + ` ${t('minute')}` + (duration.minutes() > 1 ? 's' : ''))
    if (duration.hours() === 0 && duration.minutes() === 0 && duration.seconds()) parts.push(duration.seconds() + ` ${t('second')}` + (duration.seconds() > 1 ? 's' : ''))

    return parts.join(' ').trim()
}

export function get_date_progress_percent(start_date: Date | string, end_date: Date | string, fulfilment_date: Date | string = new Date()) {
    const start = typeof start_date === 'string' ? new Date(start_date).getTime() : start_date.getTime()
    const end = typeof end_date === 'string' ? new Date(end_date).getTime() : end_date.getTime()
    const current = typeof fulfilment_date === 'string' ? new Date(fulfilment_date).getTime() : fulfilment_date.getTime()

    if (end <= start) return 100
    if (current <= start) return 0
    if (current >= end) return 100

    const total_duration = end - start
    const elapsed = current - start

    return (elapsed / total_duration) * 100
}
