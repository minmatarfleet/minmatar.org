import type { Recruit } from '@dtypes/api.minmatar.org'
import { eve_day_short } from '@helpers/date'
import { fill } from '@helpers/text'

type Translate = (key: any) => string

/** "Dec 22" in EVE time, with the year when it isn't this one. */
function day(iso: string, lang: string, now: Date): string {
    const year = new Date(iso).getUTCFullYear() !== now.getUTCFullYear()
    return eve_day_short(lang, iso, { year })
}

/** What became of an accepted pilot, in words. */
export function recruit_status(recruit: Recruit, t: Translate, lang: string, now: Date = new Date()): string {
    switch (recruit.status) {
        case 'not_in_game':
            return t('recruits.not_in_game')
        case 'trial':
            return recruit.trial_day === null
                ? t('corporations.members.on_trial')
                : fill(t('trial.aria_day'), { day: recruit.trial_day })
        case 'on_leave':
            return t('corporations.detail.status_on_leave')
        case 'member':
            return recruit.member_since === null
                ? t('member')
                : fill(t('recruits.member_since'), { date: day(recruit.member_since, lang, now) })
        case 'moved':
            return fill(t('recruits.moved'), { corporation: recruit.moved_to ?? t('unknown_corporation') })
        case 'left':
            return t('applications.history.tag_left')
        default: {
            const unexpected: never = recruit.status
            return unexpected
        }
    }
}
