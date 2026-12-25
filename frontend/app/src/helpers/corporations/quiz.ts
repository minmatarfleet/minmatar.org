import type { QuizMatch, QuizNeed, QuizOther } from '@dtypes/api.minmatar.org'
import type { ui } from '@i18n/ui'
import { semantic_list } from '@helpers/array'

type UiKey = keyof typeof ui['en']
type Translate = (key: UiKey) => string

export const QUIZ_PATH = '/alliance/corporations/quiz/'
export const QUIZ_RESULT_PATH = `${QUIZ_PATH}result/`

export const QUIZ_ACTIVITIES = ['small_gangs', 'big_fleets', 'black_ops', 'capitals', 'mining', 'everything'] as const
export const QUIZ_TIMES = ['daytime', 'evenings', 'late_nights', 'weekends'] as const
export const QUIZ_EXPERIENCES = ['new_to_eve', 'new_to_pvp', 'experienced'] as const
/** What an experienced pilot brings; nobody else is asked. */
export const QUIZ_CHARACTERS = ['main', 'alts', 'capital_alts'] as const
export const QUIZ_SIZES = ['small', 'big', 'either'] as const
/** The questions, in order. Each is also its answer's name in the result's address. `characters` is for experienced pilots only. */
export const QUIZ_QUESTIONS = ['activity', 'when', 'experience', 'characters', 'size'] as const

export type QuizTime = typeof QUIZ_TIMES[number]
export type QuizRegion = 'US' | 'EU' | 'AU'

export interface QuizAnswers {
    activity:   typeof QUIZ_ACTIVITIES[number]
    when:       QuizTime
    experience: typeof QUIZ_EXPERIENCES[number]
    size:       typeof QUIZ_SIZES[number]
    /** Null when they weren't asked. */
    characters: typeof QUIZ_CHARACTERS[number] | null
    /** Minutes the pilot's clock is ahead of EVE time. */
    offset:     number
}

/** The hours each answer means, on the pilot's own clock; weekends are days. */
export const QUIZ_HOURS: Record<Exclude<QuizTime, 'weekends'>, { from: number, to: number }> = {
    daytime: { from: 9, to: 17 },
    evenings: { from: 18, to: 23 },
    late_nights: { from: 23, to: 4 },
}

/** Whether an hour of the day is inside a window that may pass midnight. */
export function in_hours(hour: number, { from, to }: { from: number, to: number }): boolean {
    return from < to ? hour >= from && hour < to : hour >= from || hour < to
}

// The middle of the hours meant, on the pilot's clock. A weekend's fleets are in its evenings.
const MIDDLE: Record<QuizTime, number> = { daytime: 13, evenings: 20.5, late_nights: 1.5, weekends: 20.5 }
// The middle of each region's evening (18:00 to 23:00 in New York, Berlin and Sydney) in EVE time.
const REGION_MIDDLE: Record<QuizRegion, number> = { US: 1.5, EU: 19.5, AU: 9.5 }

/** The region whose evening is closest to when the pilot plays. */
export function quiz_region(when: QuizTime, offset: number): QuizRegion {
    const played = MIDDLE[when] - offset / 60
    const hours_from = (middle: number) => {
        const apart = (((played - middle) % 24) + 24) % 24
        return Math.min(apart, 24 - apart)
    }
    return (Object.keys(REGION_MIDDLE) as QuizRegion[])
        .reduce((closest, region) => hours_from(REGION_MIDDLE[region]) < hours_from(REGION_MIDDLE[closest]) ? region : closest)
}

const one_of = <T extends string>(values: readonly T[], value: string | null): T | null =>
    values.find((known) => known === value) ?? null

const MAX_OFFSET = 14 * 60

/** The answers in the result's address, or null when one is missing or unknown. */
export function quiz_answers(params: URLSearchParams): QuizAnswers | null {
    const activity = one_of(QUIZ_ACTIVITIES, params.get('activity'))
    const when = one_of(QUIZ_TIMES, params.get('when'))
    const experience = one_of(QUIZ_EXPERIENCES, params.get('experience'))
    const size = one_of(QUIZ_SIZES, params.get('size'))
    const offset = Number(params.get('offset') ?? 0)
    if (!activity || !when || !experience || !size) return null
    const characters = experience === 'experienced' ? one_of(QUIZ_CHARACTERS, params.get('characters')) : null
    return { activity, when, experience, characters, size, offset: Math.abs(offset) <= MAX_OFFSET ? offset : 0 }
}

/** The code of the recruitment link the pilot came through (/go/<code>/quiz), if any. */
export function link_code(params: URLSearchParams): string {
    const code = params.get('via')?.toLowerCase() ?? ''
    return /^[a-z0-9]{1,12}$/.test(code) ? code : ''
}

/** Adds the recruitment link's code to a path, so the application can keep it. */
export function with_link_code(path: string, code: string): string {
    return code ? `${path}?via=${code}` : path
}

export interface QuizLine {
    fits:   boolean
    label:  string
    detail: string
}

const ACTIVITY_DETAILS = {
    small_gangs: ['corporations.quiz.kills_share', null],
    big_fleets: ['corporations.quiz.kills_share', null],
    black_ops: ['corporations.quiz.black_ops_pilots', 'corporations.quiz.no_black_ops_pilots'],
    capitals: ['corporations.quiz.capital_pilots', 'corporations.quiz.no_capital_pilots'],
    mining: ['corporations.quiz.mining_pilots', 'corporations.quiz.no_mining_pilots'],
} as const satisfies Record<Exclude<QuizAnswers['activity'], 'everything'>, readonly [UiKey, UiKey | null]>

const NEEDED = {
    kills: 'corporations.quiz.kills_needed',
    skill_points: 'corporations.quiz.skill_points_needed',
    ships: 'corporations.quiz.ships_needed',
} as const satisfies Record<QuizNeed['kind'], UiKey>

const ONCE = {
    kills: 'corporations.quiz.once_kills',
    skill_points: 'corporations.quiz.once_skill_points',
    ships: 'corporations.quiz.once_ships',
} as const satisfies Record<QuizNeed['kind'], UiKey>

const count = (t: Translate, key: UiKey, value: number) => t(key).replace('~COUNT', String(value))

const need_text = (t: Translate, texts: Record<QuizNeed['kind'], UiKey>, need: QuizNeed) =>
    t(texts[need.kind]).replace('~AMOUNT', `${(need.amount ?? 0) / 1_000_000}M`)

/** Evenings and weekends are the pilot's own region's; the middle of a day or a night is somebody else's evening. */
const names_region = (when: QuizTime) => when === 'evenings' || when === 'weekends'

function when_label(t: Translate, { when, offset }: QuizAnswers): string {
    return names_region(when)
        ? t(`corporations.quiz.region_${when as 'evenings' | 'weekends'}`).replace('~REGION', quiz_region(when, offset))
        : t(`corporations.quiz.${when}`)
}

const region_pilots = (t: Translate, pilots: number, region: QuizRegion) => pilots > 0
    ? count(t, pilots === 1 ? 'corporations.quiz.region_pilot' : 'corporations.quiz.region_pilots', pilots).replace('~REGION', region)
    : `${region}TZ`

/** A line for each answer that says something about the corporation: a miss is shown, never hidden. */
export function quiz_lines(t: Translate, lang: string, answers: QuizAnswers, corporation: QuizMatch['corporation']): QuizLine[] {
    const region = quiz_region(answers.when, answers.offset)
    const lines: QuizLine[] = []

    if (answers.activity !== 'everything') {
        const [some, none] = ACTIVITY_DETAILS[answers.activity]
        const measure = corporation.activity_measure
        // Black ops pilots aren't counted out loud: their tribe hides its roster.
        const nobody = measure === null ? !corporation.fits_activity : measure === 0
        // Nothing to say until its stats are in.
        const detail = corporation.pilots === null ? '' : count(t, nobody && none ? none : some, measure ?? 0)
        lines.push({ fits: corporation.fits_activity, label: t(`corporations.quiz.${answers.activity}`), detail })
    }

    lines.push({
        fits: corporation.fits_region,
        label: when_label(t, answers),
        detail: corporation.fits_region && corporation.region_pilots > 0
            ? region_pilots(t, corporation.region_pilots, region)
            : semantic_list(lang, corporation.regions.map((name) => `${name}TZ`)),
    })

    if (answers.experience !== 'experienced') {
        const own_words = corporation.new_pilots_line
            || t(answers.experience === 'new_to_eve' && answers.activity !== 'mining' ? 'corporations.quiz.for_new_pilots' : 'corporations.quiz.nothing_needed')
        const missing = corporation.need ? need_text(t, NEEDED, corporation.need) : ''
        lines.push({
            fits: corporation.fits_experience,
            label: t(`corporations.quiz.${answers.experience}`),
            detail: corporation.fits_experience ? own_words : missing,
        })
    } else if (corporation.need) {
        // Experienced pilots can still fall short of what it asks for.
        lines.push({ fits: corporation.fits_experience, label: t('corporations.quiz.experienced'), detail: need_text(t, NEEDED, corporation.need) })
    }

    // "Capitals" as what they want to do already has this line.
    if (answers.characters === 'capital_alts' && answers.activity !== 'capitals')
        lines.push({
            fits: corporation.fits_characters,
            label: t('corporations.quiz.capital_alts'),
            detail: corporation.pilots === null
                ? ''
                : count(t, corporation.capital_pilots > 0 ? 'corporations.quiz.capital_pilots' : 'corporations.quiz.no_capital_pilots', corporation.capital_pilots),
        })

    if (answers.size !== 'either')
        lines.push({
            fits: corporation.fits_size,
            label: t(`corporations.quiz.${answers.size}`),
            detail: corporation.pilots === null
                ? ''
                : count(t, corporation.pilots === 1 ? 'corporations.quiz.pilot' : 'corporations.quiz.pilots', corporation.pilots),
        })

    return lines
}

/** Why another corporation is worth a look, and who plays when the pilot does. */
export function quiz_other_text(t: Translate, answers: QuizAnswers, other: QuizOther): { reason: string, pilots: string } {
    const region = quiz_region(answers.when, answers.offset)
    const reasons = {
        need: () => other.need ? need_text(t, ONCE, other.need) : t('corporations.quiz.also_fits'),
        after_academy: () => t('corporations.quiz.after_academy'),
        also_fits: () => t('corporations.quiz.also_fits'),
        region: () => t(answers.when === 'weekends' ? 'corporations.quiz.flies_on' : 'corporations.quiz.flies_in')
            .replace('~WHEN', names_region(answers.when) ? when_label(t, answers) : `${region}TZ`),
    }
    return { reason: reasons[other.reason](), pilots: region_pilots(t, other.region_pilots, region) }
}
