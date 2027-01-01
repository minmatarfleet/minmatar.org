/** Navy and Open, the two line-ups of a doctrine with a Navy variant (docs/fittings.md). The API says which ships are in which. */
import type { FleetShipVolunteer } from '@helpers/api.minmatar.org/fleets'
import { form_composition, form_fleet_roles, type DoctrineComposition } from '@helpers/doctrine_editor'
import type { FleetRoleSlug } from '@/data/fleet-roles/types'
import { t_key, type i18n } from '@helpers/i18n'

type Translate = ReturnType<typeof i18n>['t']

export const DOCTRINE_VARIANTS = ['navy', 'open'] as const
export type DoctrineVariant = typeof DOCTRINE_VARIANTS[number]

export const as_variant = (value:unknown):DoctrineVariant | null =>
    DOCTRINE_VARIANTS.find((variant) => variant === value) ?? null

export const variant_name = (variant:DoctrineVariant, t:Translate):string => t(t_key('doctrine.variant_', variant))

interface StagingVariant { location_id:number, name:string, variant:DoctrineVariant }

/** What both a doctrine from the API and the site's own view of one carry. */
export interface HasVariants {
    navy_variant?:      boolean
    default_variant?:   DoctrineVariant | null
    staging_variants?:  StagingVariant[]
}

/** The variant to show: the one asked for, else the home staging's default. Null for a doctrine without. */
export const shown_variant = (doctrine:HasVariants, asked:unknown):DoctrineVariant | null =>
    doctrine.navy_variant ? as_variant(asked) ?? doctrine.default_variant ?? 'open' : null

/** What a fleet from here starts on. Null for a doctrine without variants. */
export const variant_at = (doctrine:HasVariants, location_id:number | null | undefined):DoctrineVariant | null =>
    doctrine.navy_variant
        ? doctrine.staging_variants?.find((staging) => staging.location_id === location_id)?.variant ?? 'open'
        : null

/**
 * The "Navy variant" switch and each staging's default, from a doctrine form.
 * Nothing when the form has no switch (an older page): that keeps them. The
 * defaults go along only while it is on.
 */
export function variant_choices(form:FormData):{ navy_variant?:boolean, default_variants?:Record<string, DoctrineVariant> } {
    if (!form.has('navy_variant')) return {}
    if (!['true', 'on'].includes(String(form.get('navy_variant')))) return { navy_variant: false }
    const chosen = [...form.entries()].flatMap(([field, value]) => {
        const location_id = field.match(/^default_variant_(\d+)$/)?.[1]
        const variant = as_variant(value)
        return location_id && variant ? [[location_id, variant] as const] : []
    })
    return { navy_variant: true, default_variants: Object.fromEntries(chosen) }
}

/**
 * The Navy ships from a doctrine form, whose fields are the Open ones with
 * `navy_` in front. Nothing while the switch is off, or when the form doesn't
 * say (`navy_ships`): the API then keeps them, or starts them from the Open ones.
 */
export function navy_ships(form:FormData):{ navy_composition?:DoctrineComposition, navy_fleet_roles?:Record<string, FleetRoleSlug> } {
    if (!variant_choices(form).navy_variant || form.get('navy_ships') !== 'true') return {}
    return {
        navy_composition: form_composition(form, 'navy_'),
        ...(form.has('page_roles') ? { navy_fleet_roles: form_fleet_roles(form, 'navy_') } : {}),
    }
}

const FITTING_LISTS = ['primary_fittings', 'secondary_fittings', 'support_fittings', 'utility_fittings', 'alts_fittings', 'capitals_fittings'] as const

interface Placed { id:number, ship_id:number, variants?:DoctrineVariant[] }
type Lists = { [list in typeof FITTING_LISTS[number]]?: Placed[] }

/** The doctrine with only this variant's ships; as it is without a variant. */
export function in_variant<Doctrine extends Lists>(doctrine:Doctrine, variant:DoctrineVariant | null):Doctrine {
    if (!variant) return doctrine
    const lists = FITTING_LISTS
        .filter((list) => doctrine[list])
        .map((list) => [list, doctrine[list]!.filter(({ variants }) => variants?.includes(variant))])
    return { ...doctrine, ...Object.fromEntries(lists) }
}

/**
 * Who has to pick another ship when the fleet switches to this variant, per
 * hull, the most first. `kept` are fits the FC added to the fleet: those stay.
 */
export function pick_again_hulls(
    doctrine:Lists,
    variant:DoctrineVariant,
    volunteers:Pick<FleetShipVolunteer, 'fitting_id'>[],
    kept:Set<number>,
):{ ship_id:number, count:number }[] {
    const placed = FITTING_LISTS.flatMap((list) => doctrine[list] ?? [])
    // A fit can be listed once per variant, each with its own role.
    const stays = new Set(placed.filter(({ variants }) => variants?.includes(variant)).map(({ id }) => id))
    const dropped = new Map(placed
        .filter(({ id }) => !kept.has(id) && !stays.has(id))
        .map(({ id, ship_id }) => [id, ship_id]))
    const counts = new Map<number, number>()
    for (const { fitting_id } of volunteers) {
        const ship_id = dropped.get(fitting_id ?? 0)
        if (ship_id) counts.set(ship_id, (counts.get(ship_id) ?? 0) + 1)
    }
    return [...counts].map(([ship_id, count]) => ({ ship_id, count })).sort((a, b) => b.count - a.count)
}

/** "3 Augoror pilots have to pick again." Null when nobody does. */
export function pick_again_text(hulls:{ name:string, count:number }[], t:Translate):string | null {
    if (hulls.length === 0) return null
    const total = hulls.reduce((sum, { count }) => sum + count, 0)
    if (hulls.length === 1)
        return t(total === 1 ? 'fleets.bring.pick_again_one' : 'fleets.bring.pick_again')
            .replace('{count}', String(total))
            .replace('{ship}', hulls[0].name)
    return t('fleets.bring.pick_again_ships')
        .replace('{count}', String(total))
        .replace('{ships}', hulls.map(({ name, count }) => `${count} ${name}`).join(', '))
}
