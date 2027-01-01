import type { FittingTagSlug } from '@dtypes/api.minmatar.org'
import type { CapitalClass, CapitalOrder } from '@helpers/doctrine_groups'
import { FLEET_ROLE_SLUGS } from '@/data/fleet-roles'
import type { FleetRoleSlug } from '@/data/fleet-roles/types'
import { can, can_custom, feature_allows, legacy_superuser, type GateContext } from '@helpers/gates'

/** The fitting tags the editor offers (backend FittingTag): where a fit is listed, how it is flown, the rest. */
export const FITTING_TAG_GROUPS = {
    area: ['solo', 'faction_warfare', 'small_gang', 'fleet_composition', 'capitals', 'industry', 'exploration', 'pve'],
    style: [
        'brawl', 'kite', 'scram_kite', 'long_range', 'tackle', 'electronic_warfare', 'logistics', 'command_bursts',
        'area_damage', 'battlefield_points', 'farming', 'hunting', 'bombing', 'bashing', 'cyno', 'entosis',
        'escape_frigate', 'carrier', 'anti_capital', 'anti_subcapital', 'triage', 'mining', 'mining_boosts',
        'scanning',
    ],
    other: ['new_player_friendly', 'highsec', 'nullsec', 'nanogang'],
} as const satisfies Record<string, readonly FittingTagSlug[]>

/**
 * The fittings.doctrine.edit gate: the editor and the review queue. No site
 * editor existed before, so the legacy check is superuser or the pilot
 * feature. Whether a request can be approved is the API's call (`can_review`
 * on each request).
 */
export async function can_edit_doctrines(gates: GateContext): Promise<boolean> {
    return can_custom(gates, 'fittings.doctrine.edit', () =>
        legacy_superuser(gates) || feature_allows(gates, 'fittings.doctrine.edit')
    )
}

/**
 * The fittings.admin gate: create, edit, retire and restore fittings and
 * doctrines without review. The API enforces it on every route.
 */
export function can_admin_fittings(gates: GateContext): boolean {
    return can(gates, 'fittings.admin')
}

/** Doctrine roles in display order. The stored key "secondary" is Academy. */
export const DOCTRINE_ROLES = ['primary', 'secondary', 'support', 'utility', 'alts', 'capitals'] as const
export type DoctrineRole = typeof DOCTRINE_ROLES[number]
export type DoctrineComposition = Record<DoctrineRole, number[]>

export const is_doctrine_role = (value:string):value is DoctrineRole =>
    (DOCTRINE_ROLES as readonly string[]).includes(value)

/** The ships in each role of a doctrine form; `prefix` goes before each field's name. */
export const form_composition = (form:FormData, prefix = ''):DoctrineComposition =>
    Object.fromEntries(DOCTRINE_ROLES.map((role) => [
        role,
        form.getAll(`${prefix}${role}`).map((value) => parseInt(String(value))).filter((id) => !isNaN(id)),
    ])) as DoctrineComposition

/** Only the fits whose heading the editor chose; the rest follow their modules. */
export const form_fleet_roles = (form:FormData, prefix = ''):Record<string, FleetRoleSlug> => {
    const field = `${prefix}page_role_`
    return Object.fromEntries([...form.entries()]
        .filter(([key, value]) => key.startsWith(field) && /^\d+$/.test(key.slice(field.length)) && FLEET_ROLE_SLUGS.includes(value as FleetRoleSlug))
        .map(([key, value]) => [key.slice(field.length), value as FleetRoleSlug]))
}

export interface CompositionChange {
    fitting_id: number
    kind:       'added' | 'moved' | 'removed'
    from:       DoctrineRole | null
    to:         DoctrineRole | null
}

/**
 * One row per fitting whose roles changed: added, moved (one role to
 * another) or removed. A fitting in several roles gets one row per role it
 * gained or lost. Added rows come first, then moved, then removed.
 */
export function composition_changes(current:DoctrineComposition, proposed:DoctrineComposition):CompositionChange[] {
    const roles_of = (composition:DoctrineComposition, id:number) =>
        DOCTRINE_ROLES.filter((role) => (composition[role] ?? []).includes(id))
    const ids = new Set<number>()
    for (const role of DOCTRINE_ROLES)
        for (const id of [...(current[role] ?? []), ...(proposed[role] ?? [])]) ids.add(id)

    const changes:CompositionChange[] = []
    for (const id of ids) {
        const before = roles_of(current, id)
        const after = roles_of(proposed, id)
        const gained = after.filter((role) => !before.includes(role))
        const lost = before.filter((role) => !after.includes(role))
        if (gained.length === 1 && lost.length === 1) {
            changes.push({ fitting_id: id, kind: 'moved', from: lost[0], to: gained[0] })
            continue
        }
        for (const role of gained) changes.push({ fitting_id: id, kind: 'added', from: null, to: role })
        for (const role of lost) changes.push({ fitting_id: id, kind: 'removed', from: role, to: null })
    }
    const order = { added: 0, moved: 1, removed: 2 }
    return changes.sort((a, b) => order[a.kind] - order[b.kind])
}

/** A capital's class by SDE ship group (backend/fittings/capital_order.py). */
const CLASS_OF_GROUP:Record<string, CapitalClass> = {
    'Dreadnought': 'dread',
    'Lancer Dreadnought': 'dread',
    'Carrier': 'carrier',
    'Supercarrier': 'carrier',
    'Force Auxiliary': 'fax',
}
export const capital_class_of = (group:string | null | undefined):CapitalClass | null => CLASS_OF_GROUP[group ?? ''] ?? null

export const CAPITAL_ORDERS = ['primary', 'secondary'] as const satisfies readonly CapitalOrder[]
export const is_capital_order = (value:unknown):value is CapitalOrder =>
    (CAPITAL_ORDERS as readonly unknown[]).includes(value)

/** The editor's lists: one per role, with the capitals by class. */
export interface EditorSection {
    key:            Exclude<DoctrineRole, 'capitals'> | CapitalClass | 'capitals'
    role:           DoctrineRole
    capital_class?: CapitalClass | null
}
export const EDITOR_SECTIONS:EditorSection[] = [
    { key: 'primary', role: 'primary' },
    { key: 'secondary', role: 'secondary' },
    { key: 'support', role: 'support' },
    { key: 'utility', role: 'utility' },
    { key: 'dread', role: 'capitals', capital_class: 'dread' },
    { key: 'carrier', role: 'capitals', capital_class: 'carrier' },
    { key: 'fax', role: 'capitals', capital_class: 'fax' },
    { key: 'capitals', role: 'capitals', capital_class: null },
    { key: 'alts', role: 'alts' },
]

/** Hull-class filters the editor's search offers, by SDE ship group. */
export const HULL_FILTERS = ['capitals', 'logistics', 'recon'] as const
export type HullFilter = typeof HULL_FILTERS[number]

const LOGISTICS_GROUPS = ['Logistics', 'Logistics Frigate', 'Force Auxiliary']
const RECON_GROUPS = ['Force Recon Ship', 'Combat Recon Ship']

export function hull_filters_for(group:string | null | undefined, is_capital:(group:string) => boolean):HullFilter[] {
    if (!group) return []
    const filters:HullFilter[] = []
    if (is_capital(group)) filters.push('capitals')
    if (LOGISTICS_GROUPS.includes(group)) filters.push('logistics')
    if (RECON_GROUPS.includes(group)) filters.push('recon')
    return filters
}
