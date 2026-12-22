/**
 * A doctrine's ships by what they do: the Fleet Roles guides' roles, then
 * dreads, carriers, FAX and alts. The backend says each fit's role, class and
 * order (backend/fittings/helpers/fleet_roles.py, capital_order.py); this
 * arranges them and says how each looks to the viewer. The doctrine page and
 * a fleet's ships share it.
 */
import type { DoctrineType, FittingItem } from '@dtypes/layout_components'
import type { DoctrineSkillPlans, SkillPlanFlyCharacter } from '@dtypes/api.minmatar.org'
import { FLEET_ROLE_SLUGS, fleet_role_guides } from '@/data/fleet-roles'
import type { FleetRoleSlug } from '@/data/fleet-roles/types'

export type CapitalClass = 'dread' | 'carrier' | 'fax'
export type CapitalOrder = 'primary' | 'secondary'

/** Minmatar Fleet Academy (L3ARN): its logo marks the Academy fits. */
export const ACADEMY_CORPORATION_ID = 98741376

const CAPITAL_GUIDES:[CapitalClass, string][] = [
    ['dread', 'dreadnought-guide'],
    ['carrier', 'carrier-guide'],
    ['fax', 'force-auxiliary-carrier-guide'],
]
const CAPITAL_ORDERS:(CapitalOrder | null)[] = ['primary', 'secondary', null]

export type DoctrineGroupKey = FleetRoleSlug | CapitalClass | 'capitals' | 'alts'

export interface DoctrineGroup<Entry = FittingItem> {
    key:            DoctrineGroupKey
    /** The Fleet Roles guide's name; the other groups are named by `doctrine.group_<key>`. */
    name:           string | null
    guide_slug:     string | null
    fittings:       Entry[]
}

/** Where an entry goes and what comes first there. */
export interface Placement {
    where:              'role' | 'capital' | 'alt'
    doctrine_role?:     FleetRoleSlug | null
    capital_class?:     CapitalClass | null
    capital_order?:     CapitalOrder | null
    /** In the doctrine's core list: first in its role. */
    core?:              boolean
    /** Only academy pilots bring it: last in its role. */
    academy_only?:      boolean
}

export function arrange<Entry>(entries:Entry[], placement_of:(entry:Entry) => Placement):DoctrineGroup<Entry>[] {
    const placed = entries.map((entry) => ({ entry, at: placement_of(entry) }))
    type Placed = typeof placed[number]
    const sorted = (rows:Placed[], rank:(at:Placement) => number) =>
        rows.sort((a, b) => rank(a.at) - rank(b.at)).map(({ entry }) => entry)
    const role_rank = (at:Placement) => at.academy_only ? 2 : at.core ? 0 : 1
    const capital_rank = (at:Placement) => CAPITAL_ORDERS.indexOf(at.capital_order ?? null)
    // Nothing listed may go missing from the page.
    const slug_of = ({ doctrine_role }:Placement):FleetRoleSlug =>
        doctrine_role && FLEET_ROLE_SLUGS.includes(doctrine_role) ? doctrine_role : 'fleet-support'
    const capitals = placed.filter(({ at }) => at.where === 'capital')

    const groups:DoctrineGroup<Entry>[] = [
        ...fleet_role_guides.map((guide) => ({
            key: guide.slug,
            name: guide.name,
            guide_slug: guide.guide_slug,
            fittings: sorted(placed.filter(({ at }) => at.where === 'role' && slug_of(at) === guide.slug), role_rank),
        })),
        ...CAPITAL_GUIDES.map(([key, guide_slug]) => ({
            key,
            name: null,
            guide_slug,
            fittings: sorted(capitals.filter(({ at }) => at.capital_class === key), capital_rank),
        })),
        {
            key: 'capitals',
            name: null,
            guide_slug: null,
            fittings: sorted(capitals.filter(({ at }) => !at.capital_class), capital_rank),
        },
        {
            key: 'alts',
            name: null,
            guide_slug: null,
            fittings: placed.filter(({ at }) => at.where === 'alt').map(({ entry }) => entry),
        },
    ]
    return groups.filter((group) => group.fittings.length > 0)
}

export function doctrine_groups(doctrine:DoctrineType):DoctrineGroup[] {
    const core = new Set(doctrine.primary_fittings.map(({ id }) => id))
    const members = [doctrine.primary_fittings, doctrine.support_fittings, doctrine.utility_fittings].flat()
    const member_ids = new Set(members.map(({ id }) => id))
    const academy_ids = new Set(doctrine.secondary_fittings.map(({ id }) => id))
    // A fit in two lists shows once.
    const roles = [...new Map([...members, ...doctrine.secondary_fittings].map((fitting) => [fitting.id, {
        ...fitting,
        academy: academy_ids.has(fitting.id),
        academy_only: !member_ids.has(fitting.id),
    }])).values()]
    const capitals = new Set(doctrine.capitals_fittings)
    const alts = new Set(doctrine.alts_fittings ?? [])
    return arrange<FittingItem>([...roles, ...capitals, ...alts], (fitting) => ({
        ...fitting,
        where: alts.has(fitting) ? 'alt' : capitals.has(fitting) || fitting.capital_class ? 'capital' : 'role',
        core: core.has(fitting.id),
    }))
}

/** How ready one of the viewer's pilots is for a fit. */
export type FlyState = 'ready' | 'can_fly' | 'not_yet'

const STATE_ORDER:FlyState[] = ['ready', 'can_fly', 'not_yet']

const fly_state = (character:SkillPlanFlyCharacter):FlyState =>
    character.ready ? 'ready' : character.unlocked ? 'can_fly' : 'not_yet'

/** How the viewer's closest pilot stands to fly a fit; null when none has been checked yet. */
export function best_state(characters:SkillPlanFlyCharacter[]):FlyState | null {
    const states = characters.filter((character) => character.rated).map(fly_state)
    return STATE_ORDER.find((state) => states.includes(state)) ?? null
}

/** What the page knows about its viewer. */
export interface DoctrineViewer {
    /** Their main flies with the Academy. */
    academy:    boolean
    /** Their closest pilot, by fitting id. */
    states:     Map<number, FlyState>
    /** The hulls' SRP, by fitting id; only for viewers who may see SRP. */
    srp:        Map<number, number>
}

export function doctrine_viewer(view:DoctrineSkillPlans | null):DoctrineViewer {
    const states = new Map<number, FlyState>()
    const srp = new Map<number, number>()
    for (const fitting of view?.fittings ?? []) {
        const state = best_state(fitting.characters)
        if (state) states.set(fitting.fitting_id, state)
        if (fitting.srp_amount) srp.set(fitting.fitting_id, fitting.srp_amount)
    }
    return { academy: view?.academy ?? false, states, srp }
}

/** Whether a ship is one for the viewer to bring (backend/fleets/helpers/viewer_fit.py says it for a fleet). */
export type ViewerFit = 'open' | 'cant_fly_yet' | 'academy_only'

export function viewer_fit(fitting:FittingItem, { academy, states }:DoctrineViewer):ViewerFit {
    if (!academy) return fitting.academy_only ? 'academy_only' : 'open'
    return !fitting.academy && states.get(fitting.id) === 'not_yet' ? 'cant_fly_yet' : 'open'
}

/** A ship's outline and the words set into it. Color is only for what the FC wants first and for the viewer's own Academy ships. */
export interface ShipLook {
    tone:   'plain' | 'primary' | 'academy' | 'academy-faded'
    label:  'academy' | CapitalOrder | null
    faded:  boolean
}

export function ship_look(academy:boolean, capital_order:CapitalOrder | null | undefined, fit:ViewerFit):ShipLook {
    const faded = fit !== 'open'
    if (academy) return { tone: faded ? 'academy-faded' : 'academy', label: 'academy', faded }
    return { tone: capital_order === 'primary' && !faded ? 'primary' : 'plain', label: capital_order ?? null, faded }
}

/** "[FL33T] AC Tempest Fleet Issue" without the tag every alliance fit carries. */
export const short_fit_name = (name:string) => name.replace(/^\[[^\]]*\]\s*/, '') || name

/** The hull's name, or the fit's where the hull is there twice. */
export function ship_titles(fittings:FittingItem[]):Map<number, string> {
    const hulls = fittings.map(({ ship_id }) => ship_id)
    const twice = (id:number) => hulls.indexOf(id) !== hulls.lastIndexOf(id)
    return new Map(fittings.map(({ id, ship_id, ship_name, fitting_name }) =>
        [id, twice(ship_id) ? short_fit_name(fitting_name) : ship_name]))
}
