import type { QuizMatch, QuizNeed, QuizOther } from '@dtypes/api.minmatar.org'
import type { ui } from '@i18n/ui'
import { semantic_list } from '@helpers/array'

type UiKey = keyof typeof ui['en']
type Translate = (key: UiKey) => string

export const QUIZ_PATH = '/alliance/corporations/quiz/'
export const QUIZ_RESULT_PATH = `${QUIZ_PATH}result/`

export const QUIZ_ACTIVITIES = ['small_gangs', 'big_fleets', 'black_ops', 'capitals', 'mining', 'everything'] as const
/** Pilots pick any of these times, on weekdays and on weekends apart. */
export const QUIZ_TIMES = ['mornings', 'afternoons', 'evenings', 'late_nights'] as const
export const QUIZ_DAYS = ['weekday', 'weekend'] as const
export const QUIZ_EXPERIENCES = ['new_to_eve', 'new_to_pvp', 'experienced'] as const
/** What an experienced pilot brings; nobody else is asked. */
export const QUIZ_CHARACTERS = ['main', 'alts', 'capital_alts'] as const
export const QUIZ_SIZES = ['small', 'big', 'either'] as const
/** The questions, in order. Each is also its answer's name in the result's address. `characters` is for experienced pilots only. */
export const QUIZ_QUESTIONS = ['activity', 'when', 'experience', 'characters', 'size'] as const

export type QuizTime = typeof QUIZ_TIMES[number]
export type QuizPick = `${typeof QUIZ_DAYS[number]}_${QuizTime}`

const QUIZ_PICKS = QUIZ_TIMES.flatMap((time) => QUIZ_DAYS.map((days): QuizPick => `${days}_${time}`))

export interface QuizAnswers {
    activity:   typeof QUIZ_ACTIVITIES[number]
    when:       QuizPick[]
    experience: typeof QUIZ_EXPERIENCES[number]
    size:       typeof QUIZ_SIZES[number]
    /** Null when they weren't asked. */
    characters: typeof QUIZ_CHARACTERS[number] | null
    /** Minutes the pilot's clock is ahead of EVE time. */
    offset:     number
}

/** The hours each time means, on the pilot's own clock: the whole day, with no gaps. */
export const QUIZ_HOURS: Record<QuizTime, { from: number, to: number }> = {
    mornings: { from: 6, to: 12 },
    afternoons: { from: 12, to: 18 },
    evenings: { from: 18, to: 23 },
    late_nights: { from: 23, to: 6 },
}

/** A time's hours in both styles of clock; the browser knows which one the pilot uses. */
export function quiz_hours_text(t: Translate, time: QuizTime): { h12: string, h24: string } {
    const h12 = (hour: number) => hour === 12 ? t('corporations.quiz.noon') : `${hour % 12} ${hour < 12 ? 'AM' : 'PM'}`
    const h24 = (hour: number) => `${String(hour).padStart(2, '0')}:00`
    const text = (clock: (hour: number) => string) => t('corporations.quiz.hours')
        .replace('~FROM', clock(QUIZ_HOURS[time].from))
        .replace('~TO', clock(QUIZ_HOURS[time].to))
    return { h12: text(h12), h24: text(h24) }
}

const one_of = <T extends string>(values: readonly T[], value: string | null): T | null =>
    values.find((known) => known === value) ?? null

// Results shared before pilots could pick several times have one of these.
const OLD_TIMES: Record<string, QuizPick[]> = {
    daytime: ['weekday_mornings', 'weekend_mornings', 'weekday_afternoons', 'weekend_afternoons'],
    evenings: ['weekday_evenings', 'weekend_evenings'],
    late_nights: ['weekday_late_nights', 'weekend_late_nights'],
    weekends: ['weekend_mornings', 'weekend_afternoons', 'weekend_evenings', 'weekend_late_nights'],
}

/** The times in an address, with commas between; unknown ones are left out. */
function quiz_picks(value: string | null): QuizPick[] {
    const picked = (value ?? '').split(',')
    const old = picked.flatMap((time) => Object.hasOwn(OLD_TIMES, time) ? OLD_TIMES[time] : [])
    return QUIZ_PICKS.filter((pick) => picked.includes(pick) || old.includes(pick))
}

const MAX_OFFSET = 14 * 60

/** The answers in the result's address, or null when one is missing or unknown. */
export function quiz_answers(params: URLSearchParams): QuizAnswers | null {
    const activity = one_of(QUIZ_ACTIVITIES, params.get('activity'))
    const when = quiz_picks(params.get('when'))
    const experience = one_of(QUIZ_EXPERIENCES, params.get('experience'))
    const size = one_of(QUIZ_SIZES, params.get('size'))
    const offset = Number(params.get('offset') ?? 0)
    if (!activity || when.length === 0 || !experience || !size) return null
    const characters = experience === 'experienced' ? one_of(QUIZ_CHARACTERS, params.get('characters')) : null
    return { activity, when, experience, characters, size, offset: Number.isInteger(offset) && Math.abs(offset) <= MAX_OFFSET ? offset : 0 }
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

type QuizRegion = NonNullable<QuizOther['region']>

const region_pilots = (t: Translate, pilots: number, region: QuizRegion) => pilots > 0
    ? count(t, pilots === 1 ? 'corporations.quiz.region_pilot' : 'corporations.quiz.region_pilots', pilots).replace('~REGION', region)
    : `${region}TZ`

/** The share of its kills when the pilot plays or, with too few kills to say, the timezones it lists. */
function when_detail(t: Translate, lang: string, { when_kills, region, region_pilots: pilots, regions }: QuizMatch['corporation']): string {
    if (when_kills !== null) return count(t, 'corporations.quiz.kills_share', when_kills)
    if (region && pilots > 0) return region_pilots(t, pilots, region)
    return semantic_list(lang, regions.map((name) => `${name}TZ`))
}

/** A line for each answer that says something about the corporation: a miss is shown, never hidden. */
export function quiz_lines(t: Translate, lang: string, answers: QuizAnswers, corporation: QuizMatch['corporation']): QuizLine[] {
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
        fits: corporation.fits_when,
        label: t('corporations.quiz.when_you_play'),
        detail: when_detail(t, lang, corporation),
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

/** Why another corporation is worth a look, and how much it flies when the pilot plays. */
export function quiz_other_text(t: Translate, other: QuizOther): { reason: string, when: string } {
    const reasons = {
        need: () => other.need ? need_text(t, ONCE, other.need) : t('corporations.quiz.also_fits'),
        after_academy: () => t('corporations.quiz.after_academy'),
        also_fits: () => t('corporations.quiz.also_fits'),
        when: () => t('corporations.quiz.flies_when'),
    }
    const listed = other.region ? region_pilots(t, other.region_pilots, other.region) : ''
    return {
        reason: reasons[other.reason](),
        when: other.when_kills === null ? listed : count(t, 'corporations.quiz.kills_when', other.when_kills),
    }
}
