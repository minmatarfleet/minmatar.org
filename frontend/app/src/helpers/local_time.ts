/**
 * Writing a time in the pilot's own zone, which only the browser knows: these are sources of browser functions,
 * for an Alpine `x-data`. Same looks as `@helpers/date`, which writes EVE time.
 *
 *   x-data={`{ local_time: ${LOCAL_TIME}, ... }`}   ->   local_time(new Date(iso), 'en')
 */

/** `(date, lang) => "Thu 24 Dec"`, or "24 Dec 2025" when it isn't this year. */
export const LOCAL_DAY = `(date, lang) => {
    const parts = new Intl.DateTimeFormat(lang, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' }).formatToParts(date)
    const part = (type) => parts.find((one) => one.type === type).value
    return date.getFullYear() === new Date().getFullYear() ?
        part('weekday') + ' ' + part('day') + ' ' + part('month') :
        part('day') + ' ' + part('month') + ' ' + part('year')
}`

/** `(date) => "14:00"`, on a 24-hour clock. */
export const LOCAL_CLOCK = `(date) => String(date.getHours()).padStart(2, '0') + ':' + String(date.getMinutes()).padStart(2, '0')`

/** `(date, lang) => "14:00"`, or "Thu 20:30" when the pilot's day isn't the EVE day. */
export const LOCAL_TIME = `(date, lang) => {
    const clock = (${LOCAL_CLOCK})(date)
    return date.getDate() === date.getUTCDate() ? clock : date.toLocaleDateString(lang, { weekday: 'short' }) + ' ' + clock
}`
