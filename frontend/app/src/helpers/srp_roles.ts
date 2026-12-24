/** The fleet roles SRP pays for, in the order of their cards: the name and the picture of each. */
import type { TranslationKey } from '@helpers/i18n'
import type { SrpFleetRole } from '@dtypes/api.minmatar.org'
import { format_isk, ISK_COMPACT_PRECISE } from '@helpers/numbers'

/** SRP amounts keep the decimals they have: 2.75B, 300M. */
export const srp_isk = (value: number) =>
    format_isk(value, { format: { ...ISK_COMPACT_PRECISE, trim_zeros: true } })

export const SRP_ROLES: Record<SrpFleetRole, { label: TranslationKey, cover: string }> = {
    'damage': { label: 'srp.role.damage', cover: '/images/srp-damage-cover.webp' },
    'remote-repair': { label: 'srp.role.remote_repair', cover: '/images/srp-remote-repair-cover.webp' },
    'fleet-support': { label: 'srp.role.fleet_support', cover: '/images/sbcapital-srp-cover.webp' },
    'dreadnoughts': { label: 'srp.role.dreadnoughts', cover: '/images/dreads-srp-cover.webp' },
    'carriers': { label: 'srp.role.carriers', cover: '/images/carriers-srp-cover.webp' },
    'force-auxiliaries': { label: 'srp.role.force_auxiliaries', cover: '/images/srp-force-auxiliaries-cover.webp' },
    'fleet-disruption': { label: 'srp.role.fleet_disruption', cover: '/images/srp-fleet-disruption-cover.webp' },
    'cynos': { label: 'srp.role.cynos', cover: '/images/srp-cynos-cover.webp' },
    'capacitor-warfare': { label: 'srp.role.capacitor_warfare', cover: '/images/srp-capacitor-warfare-cover.webp' },
}

export const SRP_ROLE_IDS = Object.keys(SRP_ROLES) as SrpFleetRole[]

export const is_srp_role = (value: unknown): value is SrpFleetRole =>
    SRP_ROLE_IDS.includes(value as SrpFleetRole)

/** The two periods of the 90 days / All time switch, as the API names them. */
export const SRP_PERIODS = ['recent', 'all_time'] as const
export type SrpPeriod = typeof SRP_PERIODS[number]
