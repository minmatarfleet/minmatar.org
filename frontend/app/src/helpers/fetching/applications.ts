import { useTranslations } from '@i18n/utils';

const t = useTranslations('en');

import type { DualCitizenState, EveCharacterProfile, HistoryEntry } from '@dtypes/api.minmatar.org'
import type { CorporationApplications, ApplicationBasic, ApplicationDetail, CorporationStatusType } from '@dtypes/layout_components'
import {
    get_corporation_applications,
    get_corporation_applications_by_id,
} from '@helpers/api.minmatar.org/applications'
import type { ApplicationsScope } from '@helpers/corporations/applications_access'
import { get_applicant_dual_citizen } from '@helpers/api.minmatar.org/dual_citizens'
import { get_application_history } from '@helpers/api.minmatar.org/exits'
import { get_user_character, get_users_character } from '@helpers/fetching/characters'
import { get_alliance_corporations_with_extraction } from '@helpers/fetching/corporations'
import { unique_values } from '@helpers/array'

export async function get_all_corporations_applications(access_token:string, records:boolean, scope:ApplicationsScope) {
    let applications:CorporationApplications[]

    const alliance = scope.alliance ? await get_alliance_corporations_with_extraction() : []
    const api_corporations = [
        ...alliance,
        ...scope.led
            .filter((led) => !alliance.some((corporation) => corporation.corporation_id === led.corporation_id))
            .map(({ corporation_id, name }) => ({ corporation_id, corporation_name: name })),
    ]

    applications = (await Promise.all(api_corporations.map(async (corporation) => {
        const application:CorporationApplications = {
            corporation_id: corporation.corporation_id,
            corporation_name: corporation.corporation_name,
            applications: []
        }

        let api_applications = await get_corporation_applications(access_token, corporation.corporation_id)

        api_applications = api_applications.filter(application => {
            if (records && (application.status === 'accepted' || application.status === 'rejected'))
                return true

            if (!records && (application.status !== 'accepted' && application.status !== 'rejected'))
                return true

            return false
        })

        let character_profiles:EveCharacterProfile[] = []
        if (api_applications?.length > 0) {
            const not_null_applications = api_applications.filter(api_application => api_application)
            const users_ids = unique_values(not_null_applications.map(api_application => api_application?.user_id))
            character_profiles = users_ids.length > 0 ? await get_users_character(users_ids) : []
            character_profiles = character_profiles.filter(profile => profile)
        }

        application.applications = api_applications.map(application => {
            const character = character_profiles.find(character => character.user_id === application?.user_id)

            return {
                id: application.application_id,
                applied_corporation: application.corporation_id, // django corporation id
                character_id: character?.character_id ?? 0,
                character_name: character?.character_name ?? t('unknown_character'),
                corporation_id: character?.corporation_id ?? 0,
                corporation_name: character?.corporation_name ?? t('unknown_corporation'),
                status: application.status,
                created_at: application.created_at ?? null,
                updated_at: application.updated_at ?? null,
            } as ApplicationBasic
        })

        return application
    })))

    applications = applications.filter( (i) => i.applications.length > 0 )

    return applications
}

export async function get_application_by_id(access_token:string, corporation_id:number, application_id:number) {
    const api_application = await get_corporation_applications_by_id(access_token, corporation_id, application_id)

    const character = await get_user_character(api_application.user_id)

    return {
        id: api_application.application_id,
        applied_corporation: api_application.corporation_id,
        status: api_application.status as CorporationStatusType,
        character_id: character?.character_id ?? 0,
        character_name: character?.character_name ?? t('unknown_character'),
        corporation_id: character?.corporation_id ?? 0,
        corporation_name: character?.corporation_name ?? t('unknown_corporation'),
        description: api_application.description,
        created_at: api_application.created_at,
        updated_at: api_application.updated_at,
        alts: api_application.characters.filter( (i) => i.character_id !== character?.character_id ),
        rejection_reason: api_application.rejection_reason ?? null,
        rejection_note: api_application.rejection_note ?? null,
    } as ApplicationDetail
}

/**
 * Recruiters of the corporation see the applicant's alliance history (#3198)
 * and the lazy recruiter activity panel. A 403/404 from history returns null
 * (not a recruiter); a thrown error is a transient failure, so keep the
 * activity partial enabled (its own endpoint enforces 403).
 */
export async function get_application_recruiter_context(
    access_token: string,
    application_id: number,
): Promise<{ history: HistoryEntry[] | null; show_activity: boolean; dual_citizen: DualCitizenState | null }> {
    // Refused for who doesn't review it; the page is fine without it.
    const dual_citizen_promise = get_applicant_dual_citizen(access_token, application_id).catch(() => null)
    try {
        const history = await get_application_history(access_token, application_id)
        return { history, show_activity: history !== null, dual_citizen: await dual_citizen_promise }
    } catch {
        return { history: null, show_activity: true, dual_citizen: await dual_citizen_promise }
    }
}