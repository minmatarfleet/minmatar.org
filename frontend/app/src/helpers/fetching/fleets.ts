import { useTranslations } from '@i18n/utils';
const t = useTranslations('en');

import type {
    FleetUI,
    FleetItem,
    DoctrineType,
    FleetCompositionUI,
    FleetRadarUI,
    CharacterBasic,
    Locales,
    FleetTrackingTexts,
    Tracking,
} from '@dtypes/layout_components'
import type { EveCharacterProfile, Fleet, FleetDetail, FleetMember, FleetMetrics, FleetCommanderMetrics, RestrictedResponse } from '@dtypes/api.minmatar.org'
import {
    get_fleets_v3,
    get_fleet_by_id,
    get_fleet_access,
    get_fleets_metrics,
    get_fleet_commander_metrics,
} from '@helpers/api.minmatar.org/fleets'
import { get_route } from '@helpers/api.eveonline/routes'
import { get_user_character } from '@helpers/fetching/characters'
import { fetch_doctrine_by_id } from '@helpers/fetching/doctrines'
import { get_campaign } from '@helpers/api.minmatar.org/campaigns'
import { get_system_sun_type_id } from '@helpers/sde/map'
import { get_fleet_users } from '@helpers/api.minmatar.org/fleets'
import { time_diff_text } from '@helpers/date'
import { settled_value } from '@helpers/settled'
import { host_group_ref } from '@helpers/fleet_hosts'

const SOSALA_SYSTEM_ID = 30003070
const DEFAULT_STAGGERING_SYSTEM = SOSALA_SYSTEM_ID
// A long campaign's history can hold more ids than fit in a request line (4,094 bytes); it asks for the year.
const METRICS_BY_ID_LIMIT = 100

export async function fetch_fleets_auth(
    access_token:string,
    upcoming:boolean = true,
    simplified:boolean = false,
    fc_metrics:FleetCommanderMetrics[] | Promise<FleetCommanderMetrics[]> | null = null,
    host_group_id:number | null = null,
    campaign_id:number | null = null,
) {
    let api_fleets:Fleet[]

    // The FC metrics don't depend on the fleets, so they are requested
    // together. The fleet metrics wait for the ids: counting every fleet of
    // the year took longer than the two requests. A fleets failure is still
    // the error thrown.
    const fc_metrics_promise = simplified ? null : Promise.resolve(fc_metrics ?? get_fleet_commander_metrics(access_token))
    fc_metrics_promise?.catch(() => null)

    api_fleets = await get_fleets_v3(access_token, upcoming ? 'active' : 'recent', host_group_id, campaign_id)
    api_fleets = api_fleets.filter(api_fleet => api_fleet.fleet_commander)
    if (!upcoming)
        api_fleets = api_fleets.filter(api_fleet => api_fleet?.tracking || new Date(api_fleet.start_time ?? 0) < new Date())
    
    const fleet_ids = api_fleets.map(api_fleet =>  api_fleet.id)

    if (!simplified) {
        const asked_ids = fleet_ids.length <= METRICS_BY_ID_LIMIT ? fleet_ids : undefined
        const fleets_metrics = fleet_ids.length > 0 ? await get_fleets_metrics(access_token, asked_ids) : []
        const fleet_commander_metrics = await (fc_metrics_promise as Promise<FleetCommanderMetrics[]>)

        return api_fleets.map( fleet => add_fleet_info(
            fleet,
            fleets_metrics,
            fleet_commander_metrics,
        ))
    }

    return api_fleets.map( fleet => add_fleet_info(fleet, [], []))
}

/** The FC's primary character comes with the fleet (fleet_commander_character_id / _name). */
export function add_fleet_info(
    fleet:Fleet,
    fleets_metrics:FleetMetrics[],
    fleet_commander_metrics:FleetCommanderMetrics[],
) {
    const fc_character_id = fleet.fleet_commander_character_id ?? null

    return {
        id: fleet.id,
        description: fleet.description,
        objective: fleet.objective,
        audience: fleet.audience,
        doctrine_id: fleet.doctrine_id,
        members_count: fleets_metrics.find(metric => metric.fleet_id === fleet.id)?.characters,
        fleet_commander_id: fc_character_id ?? 0,
        fleet_commander_name: fleet.fleet_commander_name ?? t('not_available'),
        fleet_commander_alt_id: fleet.fleet_commander_alt_character_id ?? null,
        fleet_commander_alt_name: fleet.fleet_commander_alt_name ?? null,
        fleet_commander_fleet_count: fc_character_id === null ? undefined : fleet_commander_metrics.find(metric => metric.primary_character_id === fc_character_id)?.fleet_count,
        corporation_id: fleets_metrics.find(metric => metric.fleet_id === fleet.id)?.corporation_id,
        corporation_name: fleets_metrics.find(metric => metric.fleet_id === fleet.id)?.corporation_name,
        location: fleet.location,
        // FleetItem and FleetUI (layout_components) still call this a Date; it is the API's ISO string.
        start_time: fleet.start_time as unknown as Date,
        type: fleet.type,
        tracking: fleet.tracking as unknown as FleetItem['tracking'],  // same: the view-model's Dates are ISO strings
        status: fleet.status,
        aar_link: fleet.aar_link ?? null,
        host_group: host_group_ref(fleet.host_group),
        open_to_alliance: fleet.open_to_alliance ?? false,
        on_schedule: fleet.on_schedule ?? false,
        track_mining: fleet.track_mining ?? false,
    } as FleetItem
}

async function fetch_campaign_name(access_token:string, campaign_slug:string):Promise<string | null> {
    // The fleet payload only carries the slug. The readable name is a bonus:
    // a viewer without the campaigns feature gets a 403 and keeps the slug.
    try {
        return (await get_campaign(campaign_slug, access_token))?.name ?? null
    } catch (error) {
        console.log(`Skipping campaign name: ${error.message}`)
        return null
    }
}

export async function fetch_fleet_by_id(access_token:string, fleet_id:number) {
    return await fleet_ui(access_token, await get_fleet_by_id(access_token, fleet_id))
}

/**
 * The fleet, or, for a members-only tribe group fleet the viewer can't see,
 * only the group that hosts it (the page then shows the members-only gate).
 * Any other error throws, as fetch_fleet_by_id does.
 */
export async function fetch_fleet_access(access_token:string, fleet_id:number):Promise<
    { fleet: FleetUI, restricted: null } | { fleet: null, restricted: RestrictedResponse }
> {
    const access = await get_fleet_access(access_token, fleet_id)
    if (access.restricted)
        return { fleet: null, restricted: access.restricted }

    return { fleet: await fleet_ui(access_token, access.fleet), restricted: null }
}

async function fleet_ui(access_token:string, fleet:FleetDetail):Promise<FleetUI> {
    // FC, doctrine and campaign only need the fleet, so fetch them together.
    const [profile_result, doctrine_result, campaign_name_result] = await Promise.allSettled([
        fleet?.fleet_commander ? get_user_character(fleet.fleet_commander) : null,
        fleet?.doctrine_id ? fetch_doctrine_by_id(fleet.doctrine_id) : null,
        fleet?.campaign_slug ? fetch_campaign_name(access_token, fleet.campaign_slug) : null,
    ])
    const character_profile:EveCharacterProfile | null = settled_value(profile_result)
    const doctrine:DoctrineType | null = settled_value(doctrine_result)
    const campaign_name:string | null = settled_value(campaign_name_result)

    return {
        id: fleet.id,
        description: fleet.description,
        objective: fleet.objective,
        fleet_commander_id: character_profile?.character_id ?? 0,
        fleet_commander_name: character_profile?.character_name ?? t('unknown_character'),
        fleet_commander_alt_id: fleet.fleet_commander_alt_character_id ?? null,
        fleet_commander_alt_name: fleet.fleet_commander_alt_name ?? null,
        location: fleet.location,
        // FleetItem and FleetUI (layout_components) still call this a Date; it is the API's ISO string.
        start_time: fleet.start_time as unknown as Date,
        type: fleet.type,
        doctrine: fleet?.doctrine_id ? doctrine : null,
        doctrine_id: fleet?.doctrine_id ?? null,
        tracking: fleet.tracking as unknown as FleetItem['tracking'],  // same: the view-model's Dates are ISO strings
        audience: fleet.audience,
        disable_motd: fleet.disable_motd,
        hide_volunteers: fleet.hide_volunteers,
        track_mining: fleet.track_mining ?? false,
        status: fleet.status,
        aar_link: fleet.aar_link ?? '',
        roam_report_url: fleet.roam_report_url ?? '',
        aar_forum_url: fleet.aar_forum_url ?? '',
        campaign_id: fleet.campaign_id ?? null,
        campaign_slug: fleet.campaign_slug ?? null,
        voice_option_id: fleet.voice_option_id ?? null,
        uses_mumble: fleet.uses_mumble ?? false,
        voice_channel_id: fleet.voice_channel_id ?? null,
        mumble_open: fleet.mumble_open ?? false,
        campaign_name: campaign_name,
        host_group: host_group_ref(fleet.host_group),
        open_to_alliance: fleet.open_to_alliance ?? false,
        on_schedule: fleet.on_schedule ?? false,
        ally_fleet: fleet.ally_fleet ?? false,
        can_copy: fleet.can_copy ?? false,
        can_manage: fleet.can_manage ?? false,
        srp_covered: fleet.srp_covered ?? true,
        invite_only: fleet.invite_only ?? false,
        declassified_at: fleet.declassified_at ?? null,
        my_invite_answer: fleet.my_invite_answer ?? null,
        my_invite_wave: fleet.my_invite_wave ?? null,
        my_invite_source: fleet.my_invite_source ?? null,
        can_manage_invites: fleet.can_manage_invites ?? false,
        discord_thread_url: fleet.discord_thread_url ?? null,
    } as FleetUI
}

export function group_members_by_ship(members:FleetMember[]):FleetCompositionUI[] {
    const ship_type_ids = [...new Set(members.map(member => member.ship_type_id))];

    return ship_type_ids.map((ship_type_id) => {
        const filtered_members = members.filter((member) => member.ship_type_id === ship_type_id)

        return {
            ship_type_id: ship_type_id,
            ship_type_name: filtered_members[0].ship_type_name,
            members: filtered_members.map((member):CharacterBasic => {
                return {
                    character_id: member.character_id,
                    character_name: member.character_name
                }
            })
        } as FleetCompositionUI
    })
}

/**
 * Jumps from a member's system to staging, or -1 ("no route") when either
 * system is unknown or ESI can't route it. A fleet whose location isn't a
 * system name has no staging id; asking ESI anyway gets a 400 that used to
 * take down the whole fleet page.
 */
async function jumps_to_staging(solar_system_id:number | null, staging_solar_system_id:number | null):Promise<number> {
    if (!solar_system_id || !staging_solar_system_id)
        return -1

    try {
        const route = await get_route(solar_system_id, staging_solar_system_id)
        return route.length > 0 ? route.length - 1 : -1
    } catch (error) {
        console.log(`Skipping route ${solar_system_id} -> ${staging_solar_system_id}: ${error.message}`)
        return -1
    }
}

export async function group_members_by_location(members:FleetMember[], staging_solar_system_id:number | null = DEFAULT_STAGGERING_SYSTEM) {
    const solar_system_ids = [...new Set(members.map(member => member.solar_system_id))];

    return await Promise.all(solar_system_ids.map(async (solar_system_id) => {
        const filtered_members = members.filter((member) => member.solar_system_id === solar_system_id)
        const jumps = await jumps_to_staging(solar_system_id, staging_solar_system_id)

        return {
            solar_system_id: solar_system_id,
            solar_system_name: filtered_members[0].solar_system_name,
            start_type_id: await get_system_sun_type_id(solar_system_id),
            jumps: jumps,
            members: filtered_members.map((member):CharacterBasic => {
                return {
                    character_id: member.character_id,
                    character_name: member.character_name
                }
            })
        } as FleetRadarUI
    })) as FleetRadarUI[]
}

export async function fetch_fleet_users(access_token:string, fleet_id:number) {
    const fleet_users = await get_fleet_users(access_token, fleet_id)
        
    if (fleet_users?.length > 0) {
        return fleet_users.find(() => true)?.user_ids
    }

    return []
}

export function get_fleet_tracking_texts(locale:Locales = 'en', fleet_tracking?:Tracking): FleetTrackingTexts | false {
    try {
        const t = useTranslations(locale)
        const date_format = import.meta.env.DATETIME_FORMAT_SHORT ?? '{"year":"numeric","month":"short","day":"numeric","hour":"numeric","hourCycle":"h23","minute":"2-digit"}'

        if (fleet_tracking?.end_time) {
            const fleet_start_eve_time = new Date(fleet_tracking.start_time)
            const fleet_end_eve_time = new Date(fleet_tracking.end_time)
            const fleet_start_eve_time_text = fleet_start_eve_time.toLocaleDateString(locale, JSON.parse(date_format))
            const fleet_end_eve_time_text = fleet_end_eve_time.toLocaleDateString(locale, JSON.parse(date_format))
            const fleet_tracking_hint = t('fleet_tracking_hint').replace('FLEET_START', fleet_start_eve_time_text).replace('FLEET_END', fleet_end_eve_time_text)
            const fleet_duration_text = time_diff_text(locale, fleet_tracking.start_time, fleet_tracking.end_time)

            return {
                fleet_end_eve_time_text: fleet_end_eve_time_text,
                fleet_duration_text: fleet_duration_text,
                fleet_tracking_hint: fleet_tracking_hint,
            } as FleetTrackingTexts
        }
    } catch (error) {
        console.log(error)
    }

    return false
}