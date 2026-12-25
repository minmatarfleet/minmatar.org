// The corporation quiz's results, as its approved design shows them (#3838).
import type { QuizMatch } from '@dtypes/api.minmatar.org'
import type { QuizAnswers } from '@helpers/corporations/quiz'

const SOLTECH = { corporation_id: 98615601, corporation_name: 'Soltech Armada' }
const RATTINI = { corporation_id: 98399796, corporation_name: 'Rattini Tribe' }
const NEW_YORK = -300
const BERLIN = 60
const SYDNEY = 600

interface QuizResult {
    match:   QuizMatch
    answers: QuizAnswers
}

export const quiz_fits: QuizResult = {
    answers: { activity: 'small_gangs', when: 'evenings', experience: 'new_to_pvp', characters: null, size: 'small', offset: NEW_YORK },
    match: {
        fits: true,
        corporation: {
            ...SOLTECH,
            fits_activity: true,
            activity_measure: 51,
            fits_region: true,
            region_pilots: 63,
            regions: ['US', 'EU'],
            fits_experience: true,
            need: null,
            new_pilots_line: 'Free ships in their hangars',
            fits_characters: true,
            capital_pilots: 13,
            fits_size: false,
            pilots: 108,
        },
        others: [
            { corporation_id: 98766015, corporation_name: 'Solaris Expeditionary Corps', reason: 'also_fits', need: null, region_pilots: 23 },
            { corporation_id: 98684728, corporation_name: 'The Dark Tribe', reason: 'need', need: { kind: 'kills', amount: null }, region_pilots: 15 },
        ],
    },
}

export const quiz_academy: QuizResult = {
    answers: { activity: 'big_fleets', when: 'evenings', experience: 'new_to_eve', characters: null, size: 'big', offset: BERLIN },
    match: {
        fits: true,
        corporation: {
            corporation_id: 98741376,
            corporation_name: 'Minmatar Fleet Academy',
            fits_activity: true,
            activity_measure: 51,
            fits_region: true,
            region_pilots: 41,
            regions: ['EU', 'US', 'AU'],
            fits_experience: true,
            need: null,
            new_pilots_line: 'Teaches by playing',
            fits_characters: true,
            capital_pilots: 13,
            fits_size: true,
            pilots: 68,
        },
        others: [
            { ...SOLTECH, reason: 'after_academy', need: null, region_pilots: 60 },
            { ...RATTINI, reason: 'need', need: { kind: 'skill_points', amount: 50_000_000 }, region_pilots: 128 },
        ],
    },
}

export const quiz_experienced: QuizResult = {
    answers: { activity: 'big_fleets', when: 'evenings', experience: 'experienced', characters: 'capital_alts', size: 'big', offset: BERLIN },
    match: {
        fits: true,
        corporation: {
            ...RATTINI,
            fits_activity: true,
            activity_measure: 35,
            fits_region: true,
            region_pilots: 128,
            regions: ['EU', 'US', 'AU'],
            fits_experience: true,
            need: { kind: 'skill_points', amount: 50_000_000 },
            new_pilots_line: '',
            fits_characters: true,
            capital_pilots: 56,
            fits_size: true,
            pilots: 161,
        },
        others: [
            { ...SOLTECH, reason: 'region', need: null, region_pilots: 60 },
        ],
    },
}

export const quiz_mining: QuizResult = {
    answers: { activity: 'mining', when: 'evenings', experience: 'experienced', characters: 'main', size: 'either', offset: SYDNEY },
    match: {
        fits: false,
        corporation: {
            corporation_id: 98794163,
            corporation_name: 'Minmatar Extraction Company',
            fits_activity: true,
            activity_measure: 32,
            fits_region: false,
            region_pilots: 0,
            regions: ['EU', 'US'],
            fits_experience: true,
            need: null,
            new_pilots_line: '',
            fits_characters: true,
            capital_pilots: 13,
            fits_size: true,
            pilots: 47,
        },
        others: [{ ...RATTINI, reason: 'region', need: null, region_pilots: 23 }],
    },
}

export const quiz_no_stats: QuizResult = {
    answers: { activity: 'small_gangs', when: 'late_nights', experience: 'new_to_pvp', characters: null, size: 'small', offset: BERLIN },
    match: {
        fits: false,
        corporation: {
            corporation_id: 98003815,
            corporation_name: 'Cinder Vanguard',
            fits_activity: false,
            activity_measure: 0,
            fits_region: true,
            region_pilots: 0,
            regions: ['US'],
            fits_experience: false,
            need: { kind: 'skill_points', amount: 20_000_000 },
            new_pilots_line: '',
            fits_characters: true,
            capital_pilots: 13,
            fits_size: false,
            pilots: null,
        },
        others: [],
    },
}
