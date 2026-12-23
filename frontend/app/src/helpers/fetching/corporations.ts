import { useTranslations } from '@i18n/utils';
import { get_user_character } from '@helpers/fetching/characters'
import type { EveCharacterProfile } from '@dtypes/api.minmatar.org'

const t = useTranslations('en');

import type { Corporation, CorporationApplication, CorporationType, CorporationApplicationDetails } from '@dtypes/api.minmatar.org'
import type { CorporationObject, CorporationStatusType, CorporationMembers, CharacterKind, CharacterBasic } from '@dtypes/layout_components'
import { get_all_corporations, get_corporation_info, get_corporation_by_id } from '@helpers/api.minmatar.org/corporations'
import {
    get_corporation_applications,
    get_corporation_applications_by_id,
    get_my_corporation_requirements,
    get_my_open_application,
} from '@helpers/api.minmatar.org/applications'
import { corporations_with_open_application } from '@helpers/corporations/open_application'
import { blocking_checks } from '@helpers/corporations/requirements'

export const MINMATAR_EXTRACTION_COMPANY_ID = 98838663

// Minmatar Extraction Company is an associate corporation (Minmatar Fleet
// Associates), so the "alliance" corporations endpoint does not return it.
// It is recruiting through the alliance corporations page, so it gets
// fetched separately and appended to the list (corp page, transfer finder,
// applications list).
export const append_extraction_corporation = async (api_corporations:Corporation[]) => {
    if (api_corporations.some((corporation) => corporation.corporation_id === MINMATAR_EXTRACTION_COMPANY_ID))
        return

    try {
        const extraction_info = await get_corporation_info(MINMATAR_EXTRACTION_COMPANY_ID)
        if (!extraction_info)
            return

        // The public info endpoint carries the profile and the member count, not
        // the roster, leadership or stats the list rows have: those stay empty.
        api_corporations.push({
            active: extraction_info.active,
            trial: extraction_info.trial,
            alliance_id: extraction_info.alliance_id,
            alliance_name: extraction_info.alliance_name,
            biography: extraction_info.biography,
            executor_notes: null,
            corporation_id: extraction_info.corporation_id,
            corporation_name: extraction_info.corporation_name,
            faction_id: extraction_info.faction_id,
            faction_name: extraction_info.faction_name,
            tagline: extraction_info.tagline,
            introduction: extraction_info.introduction,
            requirements: extraction_info.requirements,
            timezones: extraction_info.timezones,
            prime_timezones: extraction_info.prime_timezones,
            type: extraction_info.type,
            members: [],
            activity_summary: null,
            ceo: null,
            directors: [],
            recruiters: [],
            stewards: [],
            leadership: [],
            discord_invite_url: null,
            highlights: null,
            human_count: null,
            member_count: extraction_info.member_count,
            created_at: null,
            media: [],
            ticker: null,
            weekday_distribution: [],
        })
    } catch (error) {
        console.log(`Error fetching Minmatar Extraction Company info: ${error.message}`)
    }
}

/** Alliance MFA corps plus M-EXC (associate that recruits via the alliance page). */
export async function get_alliance_corporations_with_extraction() {
    const api_corporations = await get_all_corporations('alliance')
    await append_extraction_corporation(api_corporations)
    return api_corporations
}

export async function get_corporations_list_auth(access_token:string, user_id:number, corporation_type:CorporationType) {
    let api_corporations:Corporation[] = []
    let corporations:CorporationObject[] = []

    api_corporations = corporation_type === 'alliance'
        ? await get_alliance_corporations_with_extraction()
        : await get_all_corporations(corporation_type)

    corporations = await Promise.all(api_corporations.map(async (api_corp) => add_status_to_corporation(access_token, api_corp, user_id) ));

    return annotate_open_application(access_token, corporations)
}

export async function get_corporations_list(corporation_type:CorporationType) {
    let api_corporations:Corporation[] = []
    let corporations:CorporationObject[] = []

    api_corporations = corporation_type === 'alliance'
        ? await get_alliance_corporations_with_extraction()
        : await get_all_corporations(corporation_type)

    corporations = api_corporations.map( (i):CorporationObject => {
        return {
            alliance_id: i.alliance_id,
            alliance_name: i.alliance_name,
            corporation_id: i.corporation_id,
            corporation_name: i.corporation_name,
            corporation_type: i.type,
            active: i.active,
            trial: i.trial,
            biography: i.biography,
            executor_notes: i.executor_notes,
            tagline: i.tagline,
            introduction: i.introduction,
            requirements: i.requirements,
            timezones: i.timezones,
            prime_timezones: i.prime_timezones,
            member_count: i.member_count,
            created_at: i.created_at,
            status: 'unauth'
        }
    } )
    
    return corporations
}

export async function get_corporation_list_by_id_auth(access_token:string, corporation_id:number, user_id: number) {
    let api_corporation:Corporation

    // The applications and the open application only need the id, so they
    // start with the corporation call. Each keeps its own failure handling.
    const applications = get_corporation_applications(access_token, corporation_id)
    const open_application = get_my_open_application(access_token)
    // Whether the viewer fails a required rule: the apply dialog then offers
    // Apply anyway. A failed lookup leaves the dialog as it was.
    const requirements = get_my_corporation_requirements(access_token, corporation_id).catch(() => null)
    applications.catch(() => null)
    open_application.catch(() => null)

    api_corporation = await get_corporation_by_id(access_token, corporation_id)

    const corporation = await add_status_to_corporation(access_token, api_corporation, user_id, applications)
    const [annotated] = await annotate_open_application(access_token, [corporation], open_application)
    const mine = await requirements
    return mine
        ? {
            ...annotated,
            requirements_blocked: !mine.can_apply,
            requirements_unmet: blocking_checks(mine.checks).map((check) => check.text),
        }
        : annotated
}

async function annotate_open_application<T extends {
    corporation_id: number
    open_application_corporation_name?: string
}>(access_token: string, corporations: T[], open_application_promise?: ReturnType<typeof get_my_open_application>) {
    try {
        const open_application = await (open_application_promise ?? get_my_open_application(access_token))
        return corporations_with_open_application(corporations, open_application)
    } catch (error) {
        const message = error instanceof Error ? error.message : String(error)
        console.log(`Error fetching open corporation application: ${message}`)
        return corporations
    }
}

const add_status_to_corporation = async (
    access_token:string,
    api_corporation:Corporation,
    user_id:number,
    applications_promise?:Promise<CorporationApplication[]>,
) => {
    let corporation_applications:CorporationApplication[]
    
    const corporation:CorporationObject = {
        corporation_id: api_corporation.corporation_id,
        corporation_name: api_corporation.corporation_name,
        alliance_id: api_corporation.alliance_id,
        alliance_name: api_corporation.alliance_name,
        corporation_type: api_corporation.type,
        active: api_corporation.active,
        trial: api_corporation.trial,
        status: 'available',
        biography: api_corporation.biography,
        executor_notes: api_corporation.executor_notes,
        tagline: api_corporation.tagline,
        introduction: api_corporation.introduction,
        requirements: api_corporation.requirements,
        timezones: api_corporation.timezones,
        prime_timezones: api_corporation.prime_timezones,
        member_count: api_corporation.member_count,
        created_at: api_corporation.created_at,
    }

    try {
        corporation_applications = await (applications_promise ?? get_corporation_applications(access_token, api_corporation.corporation_id))
    } catch (error) {
        corporation.status = 'error'
        return corporation
    }
    
    const user_application = user_id ? corporation_applications.findLast( (application) => application.user_id == user_id ) : undefined
    
    let application_detail:CorporationApplicationDetails | null = null
    try {
        if (user_application)
            application_detail = await get_corporation_applications_by_id(access_token, api_corporation.corporation_id, user_application.application_id)
        else
            corporation.application_updated = new Date()
    } catch (error) {
        corporation.application_updated = new Date()
    }

    if (user_application !== undefined)
        corporation.status = user_application.status as CorporationStatusType

    if (application_detail?.updated_at)
        corporation.application_updated = application_detail.updated_at

    return corporation
}

export async function get_user_corporation_id(user_id:number) {
    let user_character:EveCharacterProfile | null = null
    user_character = (user_id ? await get_user_character(user_id) : null)
    return !user_character ? null : (user_character?.corporation_id ?? null)
}

export async function get_all_corporations_members(access_token:string) {
    let api_corporations:Corporation[]
    let corporation_members:CorporationMembers[]

    api_corporations = await get_all_corporations('alliance')

    corporation_members = (await Promise.all(api_corporations.map(async (corporation) => 
        await get_all_corporation_members(access_token, corporation.corporation_id)
    )))

    return corporation_members
}

export async function get_all_corporation_members(access_token:string, corporation_id:number) {
    let api_corporation:Corporation
    let corporation_members:CorporationMembers

    api_corporation = await get_corporation_by_id(access_token, corporation_id)

    corporation_members = {
        corporation_id: api_corporation.corporation_id,
        corporation_name: api_corporation.corporation_name,
        active: api_corporation.active,
        type: api_corporation.type,
        members: []
    }

    corporation_members.members = api_corporation.members.map(api_member => {
        const primary_character_id = api_member.primary_character_id ?? null
        const is_alt = primary_character_id !== null

        let member:CharacterKind = {
            character_id: api_member.character_id,
            character_name: api_member.character_name,
            registered: api_member.registered,
            exempt: api_member.exempt,
            is_main: !is_alt
        }
        
        if (primary_character_id !== null) {
            member.main_character = {
                character_id: primary_character_id,
                character_name: api_member.primary_character_name ?? '',
            }
        }

        return member
    })

    return corporation_members
}

export async function get_all_alliance_members(access_token:string) {
    let members:CharacterBasic[] = []    
    let api_corporations:Corporation[]
    let corporation_members:CorporationMembers[]

    api_corporations = await get_all_corporations('alliance')

    corporation_members = (await Promise.all(api_corporations.map(async (corporation) => 
        await get_all_corporation_members(access_token, corporation.corporation_id)
    )))

    corporation_members.map( (corporation) =>
        corporation.members.map( (member) => {
            members.push({
                character_id: member.character_id,
                character_name: member.character_name,
                corporation: {
                    id: corporation.corporation_id,
                    name: corporation.corporation_name,
                }
            })
        })
    )

    return members
}