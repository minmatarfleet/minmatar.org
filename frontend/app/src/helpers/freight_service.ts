import type { FreightServiceSettingsPatch } from '@dtypes/api.minmatar.org'
import { parse_isk } from '@helpers/market_settings'

/** The longest quote disclaimer the backend takes. */
export const FREIGHT_DISCLAIMER_MAX_LENGTH = 1000

const DAYS_MAX = 365

const whole_number = (text: string): number | null => {
    const cleaned = text.replace(/[,\s]/g, '')
    return /^\d+$/.test(cleaned) ? parseInt(cleaned) : null
}

/**
 * Read the service settings form into the API's patch. An empty cap sends
 * null (no limit); a box that is not a whole number, or a disclaimer that is
 * too long, comes back as `invalid` with the field's name.
 */
export function read_freight_service_settings(form: FormData): { patch: FreightServiceSettingsPatch } | { invalid: string } {
    const text = (name: string) => String(form.get(name) ?? '').trim()

    const corporation_id = whole_number(text('corporation_id'))
    if (corporation_id === null || corporation_id < 1)
        return { invalid: 'corporation_id' }

    let default_max_m3: number | null = null
    if (text('default_max_m3') !== '') {
        default_max_m3 = whole_number(text('default_max_m3'))
        if (default_max_m3 === null)
            return { invalid: 'default_max_m3' }
    }

    const default_max_collateral = parse_isk(text('default_max_collateral'))
    if (Number.isNaN(default_max_collateral))
        return { invalid: 'default_max_collateral' }

    const days: Record<string, number> = {}
    for (const name of ['default_expiration_days', 'default_days_to_complete']) {
        const value = whole_number(text(name))
        if (value === null || value < 1 || value > DAYS_MAX)
            return { invalid: name }
        days[name] = value
    }

    const quote_disclaimer = text('quote_disclaimer')
    if (quote_disclaimer.length > FREIGHT_DISCLAIMER_MAX_LENGTH)
        return { invalid: 'quote_disclaimer' }

    return {
        patch: {
            corporation_id,
            default_max_m3,
            default_max_collateral,
            default_expiration_days: days.default_expiration_days,
            default_days_to_complete: days.default_days_to_complete,
            quote_disclaimer,
        },
    }
}
