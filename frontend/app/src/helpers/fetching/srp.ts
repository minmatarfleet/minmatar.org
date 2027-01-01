import { useTranslations } from '@i18n/utils';
const t = useTranslations('en');

import type { SRPUI, FleetSRPUI } from '@dtypes/layout_components'
import { get_all_corporations } from '@helpers/api.minmatar.org/corporations'
import type { SRP, SRPStatus } from '@dtypes/api.minmatar.org'
import { get_fleet_srp, get_srp_losses } from '@helpers/api.minmatar.org/srp'
import { claim_as_loss, type SrpLoss } from '@helpers/srp_claim'
import { unique_values, get_unique_by_key } from '@helpers/array'
import { get_ships_type } from '@helpers/sde/ships'

export async function fetch_srps(access_token:string, status:SRPStatus = 'pending') {
    let api_fleet_srps:SRP[]

    const api_corporations = await get_all_corporations('alliance')
    const CORP_NAMES = {}
    const ship_types = {}
    api_corporations.map(api_corporation => CORP_NAMES[api_corporation.corporation_id] = api_corporation.corporation_name)

    api_fleet_srps = await get_fleet_srp(access_token, { status: status})
    const fleet_ids = unique_values(api_fleet_srps.map(srp => srp.fleet_id))
    
    const ships_id = api_fleet_srps.flatMap(api_fleet_srp => api_fleet_srp.ship_type_id)
    const ship_class = await get_ships_type(ships_id)
    ship_class.map(i => {
        ship_types[i.ship_id] = i.type
    })

    const fleets_srps = fleet_ids.map(fleet_id => {
        const srps = api_fleet_srps.filter(srp => srp.fleet_id === fleet_id).map(api_srp => {
            return {
                id: api_srp.id,
                character_id: api_srp.character_id,
                character_name: api_srp.character_name,
                amount: api_srp.amount,
                external_killmail_link: api_srp.external_killmail_link,
                fleet_id: api_srp.fleet_id ?? 0,
                primary_character_id: api_srp.primary_character_id,
                primary_character_name: api_srp.primary_character_name,
                ship_name: api_srp.ship_name,
                ship_type_id: api_srp.ship_type_id,
                killmail_id: api_srp.killmail_id,
                status: api_srp.status,
                is_corp_ship: api_srp.is_corp_ship,
                corporation_id: api_srp.corp_id,
                corporation_name: (api_srp.corp_id !== null ? CORP_NAMES[api_srp.corp_id] : undefined) ?? 'Unknown Corporation',
                category: api_srp.category,
                comments: api_srp.comments ?? '',
                ship_type: ship_types[api_srp.ship_type_id] ?? t('unknown_ship'),
                combat_log_id: api_srp.combat_log_id,
                not_tracked_in_fleet: api_srp.not_tracked_in_fleet ?? false,
            fleet_start_time: api_srp.fleet_start_time ?? null,
            killmail_time: api_srp.killmail_time ?? null,
            solar_system_name: api_srp.solar_system_name ?? '',
            fit_check: api_srp.fit_check ?? null,
            paid_at: api_srp.paid_at,
            paid_by_name: api_srp.paid_by_name,
            } as SRPUI
        })

        return {
            fleet_id: fleet_id,
            srps: srps,
        } as FleetSRPUI
    })

    return {
        ship_types: get_unique_by_key(ship_class, 'type').map(i => i.type).sort(),
        fleets_srps: fleets_srps.sort((a, b) => a.fleet_id - b.fleet_id)
    }
}

export async function fetch_fleet_srps(access_token:string, fleet_id?: number, status:SRPStatus = 'pending') {
    const api_corporations = await get_all_corporations('alliance')
    const CORP_NAMES = {}
    api_corporations.map(api_corporation => CORP_NAMES[api_corporation.corporation_id] = api_corporation.corporation_name)

    return (await get_fleet_srp(access_token, { fleet_id: fleet_id, status: status}))
    .filter(api_srp => fleet_id === undefined ? api_srp.fleet_id === null : api_srp.fleet_id === fleet_id)
    .map(api_srp => {
        return {
            id: api_srp.id,
            character_id: api_srp.character_id,
            character_name: api_srp.character_name,
            amount: api_srp.amount,
            external_killmail_link: api_srp.external_killmail_link,
            fleet_id: api_srp.fleet_id,
            primary_character_id: api_srp.primary_character_id,
            primary_character_name: api_srp.primary_character_name,
            ship_name: api_srp.ship_name,
            ship_type_id: api_srp.ship_type_id,
            killmail_id: api_srp.killmail_id,
            status: api_srp.status,
            is_corp_ship: api_srp.is_corp_ship,
            corporation_id: api_srp.corp_id,
            corporation_name: (api_srp.corp_id !== null ? CORP_NAMES[api_srp.corp_id] : undefined) ?? 'Unknown Corporation',
            category: api_srp.category,
            comments: api_srp.comments ?? '',
            combat_log_id: api_srp.combat_log_id,
            not_tracked_in_fleet: api_srp.not_tracked_in_fleet ?? false,
            fleet_start_time: api_srp.fleet_start_time ?? null,
            killmail_time: api_srp.killmail_time ?? null,
            solar_system_name: api_srp.solar_system_name ?? '',
            fit_check: api_srp.fit_check ?? null,
            paid_at: api_srp.paid_at,
            paid_by_name: api_srp.paid_by_name,
        } as SRPUI
    })
}

const REJECTED_SHOWN_FOR = 30 * 24 * 60 * 60 * 1000

/** Your losses on the SRP page: still open, then what the SRP team has, then what it turned down this month. */
export async function fetch_my_losses(access_token:string, user_id:number):Promise<SrpLoss[]> {
    const [ open, pending, rejected ] = await Promise.all([
        get_srp_losses(access_token),
        get_fleet_srp(access_token, { status: 'pending', user_id }),
        get_fleet_srp(access_token, { status: 'rejected', user_id }),
    ])
    // Submitted again: only the claim that waits counts.
    const again = new Set(pending.map(({ killmail_id }) => killmail_id))
    const recent = (claim:SRP) => !again.has(claim.killmail_id) && Boolean(claim.denied_at) && Date.now() - new Date(claim.denied_at ?? 0).getTime() < REJECTED_SHOWN_FOR
    return [...open, ...[...pending, ...rejected.filter(recent)].map(claim_as_loss)]
}
