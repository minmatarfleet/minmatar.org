// Fixtures for Corporation applications > Recruits. Made-up pilots.
import type { Recruit, Recruits } from '@dtypes/api.minmatar.org'

export const recruit = (fields: Partial<Recruit> = {}): Recruit => ({
    application_id: 1,
    character_id: 2110000001,
    character_name: 'Ilsa Sorn',
    recruited_by: 'Tev Marrow',
    status: 'not_in_game',
    trial_day: null,
    member_since: null,
    moved_to: null,
    discord_id: '900000000000000001',
    ...fields,
})

const everyone: Recruit[] = [
    recruit(),
    recruit({ application_id: 2, character_id: 2110000002, character_name: 'Kaelen Vorn', recruited_by: 'Halla Brenn', status: 'trial', trial_day: 9 }),
    recruit({ application_id: 3, character_id: 2110000003, character_name: 'Orrin Dahl', recruited_by: null, status: 'trial', trial_day: 17 }),
    recruit({ application_id: 4, character_id: 2110000004, character_name: 'Toma Rask', recruited_by: 'Halla Brenn', status: 'trial', trial_day: 21 }),
    recruit({ application_id: 5, character_id: 2110000005, character_name: 'Mira Aldis', status: 'on_leave' }),
    recruit({ application_id: 6, character_id: 2110000006, character_name: 'Jorin Dask', status: 'member', member_since: '2026-12-22T18:00:00Z' }),
    recruit({ application_id: 7, character_id: 2110000007, character_name: 'Pell Eskar', recruited_by: 'Halla Brenn', status: 'moved', moved_to: 'Example Corp Two' }),
    recruit({ application_id: 8, character_id: 2110000008, character_name: 'Rusk Ulma', recruited_by: 'Halla Brenn', status: 'left', discord_id: null }),
]

/** What a CEO or director reads. */
export const recruits_for_leader: Recruits = { view: 'corporation', corporation_id: 98000001, recruits: everyone }

/** What Halla Brenn, a recruiter, reads. */
export const recruits_for_recruiter: Recruits = {
    view: 'recruiter',
    corporation_id: null,
    recruits: everyone
        .filter(({ recruited_by }) => recruited_by === 'Halla Brenn')
        .map((row) => ({ ...row, recruited_by: null })),
}

/** The longest names EVE allows, and a pilot whose character isn't known. */
export const recruits_with_long_names: Recruit[] = [
    recruit({
        character_name: 'Wolfgang Amadeus Thunderstruck Mozart',
        recruited_by: 'Bartholomew Longfellow Ravensworth IV',
        status: 'moved',
        moved_to: 'The Extraordinarily Long Corporation Name Company',
    }),
    recruit({ application_id: 2, character_id: null, character_name: 'Unknown', recruited_by: null, discord_id: null }),
]
