/** What to bring: how many of each ship the FC asks for, to and from the fleet's ship targets. */
import type { Doctrine } from '@dtypes/api.minmatar.org'
import type { FleetCompositionEntry, ShipTargetLine, ShipTargetProgress } from '@helpers/api.minmatar.org/fleets'

export interface WantedShip {
    /** The form field: `line_<id>` for a line over several hulls, `ship_<type id>` for one hull. */
    field:      string
    name:       string
    /** The hull to picture; null for a ship class. */
    ship_id:    number | null
    count:      number
}

export interface Hull {
    ship_id:    number
    name:       string
}

export const unique_hulls = (hulls:Hull[]):Hull[] => [...new Map(hulls.map((hull) => [hull.ship_id, hull])).values()]

export const composition_hulls = (composition:FleetCompositionEntry[]):Hull[] =>
    unique_hulls(composition.map(({ ship_id, ship_name, name }) => ({ ship_id, name: ship_name || name })))

export const doctrine_hulls = (doctrine:Doctrine, name_of:(ship_id:number) => string | undefined):Hull[] =>
    unique_hulls([
        doctrine.primary_fittings,
        doctrine.support_fittings,
        doctrine.utility_fittings ?? [],
        doctrine.secondary_fittings,
        doctrine.capitals_fittings ?? [],
        doctrine.alts_fittings ?? [],
    ].flat().map(({ ship_id, name }) => ({ ship_id, name: name_of(ship_id) ?? name })))

const is_shared = (line:ShipTargetProgress) => line.group_ids.length > 0 || line.ship_type_ids.length !== 1

/** The lines another doctrine keeps: the ones a ship of it can fill, and every ship class, which names no hulls. */
export const lines_kept = (hulls:Hull[], targets:ShipTargetProgress[]):ShipTargetProgress[] => {
    const listed = new Set(hulls.map(({ ship_id }) => ship_id))
    return targets.filter(({ ship_type_ids, group_ids }) => group_ids.length > 0 || ship_type_ids.some((id) => listed.has(id)))
}

/** A row per hull. A line over several hulls or a ship class stays one row, with its own name. */
export function wanted_ships(hulls:Hull[], targets:ShipTargetProgress[]):WantedShip[] {
    const shared = targets.filter(is_shared)
    const in_shared = new Set(shared.flatMap(({ ship_type_ids }) => ship_type_ids))
    const single = new Map(targets.filter((line) => !is_shared(line)).map((line) => [line.ship_type_ids[0], line]))
    const listed = new Set(hulls.map(({ ship_id }) => ship_id))
    return [
        ...shared.map((line) => ({ field: `line_${line.id}`, name: line.name, ship_id: line.ship_type_ids[0] ?? null, count: line.target })),
        ...hulls.filter(({ ship_id }) => !in_shared.has(ship_id)).map(({ ship_id, name }) => ({
            field: `ship_${ship_id}`,
            name,
            ship_id,
            count: single.get(ship_id)?.target ?? 0,
        })),
        // Asked for in the Invites tab, on no list.
        ...[...single.values()].filter((line) => !listed.has(line.ship_type_ids[0])).map((line) => ({
            field: `ship_${line.ship_type_ids[0]}`,
            name: line.name,
            ship_id: line.ship_type_ids[0],
            count: line.target,
        })),
    ]
}

/** The lines a saved form asks for; a ship at 0 has none. */
export function wanted_lines(form:FormData, hulls:Hull[], targets:ShipTargetProgress[]):ShipTargetLine[] {
    const count_of = (field:string) => Math.min(999, Math.max(0, Math.floor(Number(form.get(field))) || 0))
    const by_id = new Map(targets.map((line) => [line.id, line]))
    return wanted_ships(hulls, targets)
        .map(({ field, name, ship_id }) => {
            const line = field.startsWith('line_') ? by_id.get(Number(field.slice(5))) : undefined
            return {
                name: line?.name ?? name.slice(0, 64),
                target: count_of(field),
                ship_type_ids: line?.ship_type_ids ?? (ship_id ? [ship_id] : []),
                group_ids: line?.group_ids ?? [],
            }
        })
        .filter(({ target }) => target > 0)
}
