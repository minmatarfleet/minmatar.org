/** The one ship a doctrine is pictured with, wherever it is shown, and sorted by. */
import type { FleetRoleSlug } from '@/data/fleet-roles/types'

interface CoverFitting {
    ship_id:        number
    eft_format?:    string
    ship_name?:     string
    doctrine_role?: FleetRoleSlug | null
}

/** The API's own fittings name their ship only in the fit: "[Abaddon, Pulse Abaddon]". */
const ship_name = ({ ship_name, eft_format }:CoverFitting) =>
    (ship_name ?? eft_format?.match(/^\s*\[([^,\]]+),/)?.[1] ?? '').trim().toLowerCase()

/**
 * The Core list is in no order that says which ship matters most, and often
 * has logistics first. So: its damage ship the doctrine is named after
 * ("Abaddons"), else its first damage ship, else its first ship.
 */
export function doctrine_cover<Fit extends CoverFitting>(doctrine:{ name:string, primary_fittings?:Fit[] }):Fit | undefined {
    const core = doctrine.primary_fittings ?? []
    const damage = core.filter(({ doctrine_role }) => doctrine_role === 'damage')
    const name = doctrine.name.toLowerCase()
    const namesake = damage.find((fitting) => ship_name(fitting) !== '' && name.includes(ship_name(fitting)))
    return namesake ?? damage[0] ?? core[0]
}
