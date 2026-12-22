import type { FleetCompositionEntry, FleetRefit, FleetShipVolunteer, FleetSupply, FleetSupplyEntry } from '@helpers/api.minmatar.org/fleets'
import { volunteer_matches_entry, get_fleet_supply } from '@helpers/api.minmatar.org/fleets'
import { is_capital_group } from '@helpers/ship_groups'
import { arrange, ship_look, type ShipLook } from '@helpers/doctrine_groups'
import type { useTranslations } from '@i18n/utils'
import { t_key } from '@helpers/i18n'

type Translate = ReturnType<typeof useTranslations>

export const EMPTY_SUPPLY:FleetSupply = { entries: [] }

/** Fetch contract + market availability for the fleet's ships. Never throws. */
export async function fetch_fleet_supply(access_token:string, fleet_id:number):Promise<FleetSupply> {
    try {
        return await get_fleet_supply(access_token, fleet_id)
    } catch (error) {
        console.error('Error fetching fleet supply:', error)
        return EMPTY_SUPPLY
    }
}

export function supply_for(entry:FleetCompositionEntry, supply:FleetSupply):FleetSupplyEntry | null {
    return supply.entries.find(row => row.key === entry.key) ?? null
}

export function refits_for(entry:FleetCompositionEntry, refits:FleetRefit[]):FleetRefit[] {
    return refits.filter(refit => entry.fitting_id ? refit.fitting_id === entry.fitting_id : refit.fleet_fitting_id === entry.fleet_fitting_id)
}

export function volunteers_for(entry:FleetCompositionEntry, volunteers:FleetShipVolunteer[]):FleetShipVolunteer[] {
    return volunteers.filter(volunteer => volunteer_matches_entry(volunteer, entry))
}

export const ship_row_id = (entry:FleetCompositionEntry) => `fleet-ship-${entry.key.replace(':', '-')}`

/** Each ship once: one the doctrine lists for the Academy and for everyone is everyone's. */
export function listed_once(composition:FleetCompositionEntry[]):FleetCompositionEntry[] {
    const for_all = new Set(composition.filter(({ role }) => role !== 'secondary').map(({ key }) => key))
    const listed = composition.filter(({ key, role }) => role !== 'secondary' || !for_all.has(key))
    return listed.filter(({ key }, index) => listed.findIndex((entry) => entry.key === key) === index)
}

/** The composition under the doctrine page's headings, in its order. */
export function composition_groups(composition:FleetCompositionEntry[], t:Translate) {
    return arrange(listed_once(composition), (entry) => ({
        ...entry,
        where: entry.role === 'alts' ? 'alt' : entry.role === 'capitals' || is_capital_group(entry.ship_group) ? 'capital' : 'role',
        core: entry.role === 'primary',
        academy_only: entry.role === 'secondary',
    })).map(({ key, name, fittings }) => ({
        key,
        title: name ?? t(t_key('doctrine.group_', key)),
        entries: fittings,
    }))
}

/** How the ship looks to the viewer, as on the doctrine page. */
export const entry_look = (entry:FleetCompositionEntry):ShipLook =>
    ship_look(entry.role === 'secondary', entry.capital_order, entry.viewer_fit ?? 'open')

/** The words on the ship's outline, where there is only a line of text for them. */
export function ship_mark(entry:FleetCompositionEntry, t:Translate):string | null {
    const { label } = entry_look(entry)
    return label && t(t_key('doctrine.label_', label))
}
