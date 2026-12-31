/**
 * The site's own calendar for a day, at every width, never the browser's box, which follows the pilot's locale:
 *
 *   <FlatPicker name="needed_by" value="2026-12-24" options={date_box('2026-12-20')} required />
 *
 * Reads and posts `YYYY-MM-DD`. A day before `min` can't be picked, but a stored one still shows.
 */
export const date_box = (min?: string) => ({
    dateFormat: 'Y-m-d',
    minDate: min || undefined,
    allowInput: true,
    allowInvalidPreload: true,
    disableMobile: true,
})
