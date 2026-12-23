import type { BuildSettingsBody } from '@dtypes/api.minmatar.org'

/** The build planner's settings: they count for everything a pilot plans, so a cookie keeps them. */
export interface BuildSettings {
    /** '' sells where the item usually sells. */
    sell_in: '' | 'jita';
    freight: boolean;
    buy_ore: boolean;
    /** Null: no limit. */
    max_job_hours: number | null;
    /** What materials cost next to Jita sell, in percent. */
    jita_percent: number;
    /** Null: what the refinery reported. */
    refining_tax_percent: number | null;
    /** What the pilot has at the location costs nothing. */
    use_stock: boolean;
}

export const DEFAULT_BUILD_SETTINGS: BuildSettings = {
    sell_in: '',
    freight: true,
    buy_ore: true,
    max_job_hours: null,
    jita_percent: 0,
    refining_tax_percent: null,
    use_stock: true,
}

export const BUILD_SETTINGS_COOKIE = 'build_settings'
const COOKIE_DAYS = 365

/** A number held to what the API accepts; null when there is none. */
function bounded(value: unknown, min: number, max: number): number | null {
    if (value === null || value === undefined || value === '') return null
    const number = Number(value)
    return Number.isFinite(number) ? Math.min(max, Math.max(min, number)) : null
}

function clean(values: Record<string, unknown>): BuildSettings {
    const hours = bounded(values.max_job_hours, 0, 720)
    return {
        sell_in: values.sell_in === 'jita' ? 'jita' : '',
        freight: values.freight !== false,
        buy_ore: values.buy_ore !== false,
        max_job_hours: hours ? Math.max(1, Math.round(hours)) : null,
        jita_percent: bounded(values.jita_percent, -50, 100) ?? 0,
        refining_tax_percent: bounded(values.refining_tax_percent, 0, 50),
        use_stock: values.use_stock !== false,
    }
}

/** The settings in the cookie; the defaults for whatever isn't there or can't be read. */
export function read_build_settings(cookies: { get: (name: string) => { value: string } | undefined }): BuildSettings {
    try {
        const values = JSON.parse(cookies.get(BUILD_SETTINGS_COOKIE)?.value ?? '{}')
        return clean(values && typeof values === 'object' ? values : {})
    } catch {
        return DEFAULT_BUILD_SETTINGS
    }
}

/** The settings of a sent form. A switch that is off isn't sent. */
export const form_build_settings = (form: FormData): BuildSettings => clean({
    ...Object.fromEntries(form),
    freight: form.get('freight') !== 'none',
    buy_ore: form.has('buy_ore'),
    use_stock: form.has('use_stock'),
})

/** How many differ from what the planner assumes. */
export const changed_settings = (settings: BuildSettings): number =>
    (Object.keys(DEFAULT_BUILD_SETTINGS) as (keyof BuildSettings)[])
        .filter((name) => settings[name] !== DEFAULT_BUILD_SETTINGS[name]).length

export const settings_body = (settings: BuildSettings): BuildSettingsBody => ({ ...settings })

export function save_build_settings(cookies: { set: Function, delete: Function }, settings: BuildSettings): void {
    if (changed_settings(settings) === 0)
        cookies.delete(BUILD_SETTINGS_COOKIE, { path: '/' })
    else
        cookies.set(BUILD_SETTINGS_COOKIE, JSON.stringify(settings), {
            path: '/',
            httpOnly: true,
            secure: import.meta.env.PROD,
            sameSite: 'lax',
            maxAge: COOKIE_DAYS * 86_400,
        })
}
