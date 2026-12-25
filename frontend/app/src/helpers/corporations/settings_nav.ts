import type { i18n } from '@helpers/i18n'
import { corporation_slug } from '@helpers/corporations/detail'
import type { SettingsNavGroup } from '@components/blocks/SettingsLayout.astro'

/**
 * A corporation's settings, one definition for its page's Settings tab and
 * for Admin (/admin/corporations/<id>/): the sections, their groups and the
 * partial each loads.
 */

const GROUPS = [
    { label: 'corporations.settings.group_profile', sections: [
        { id: 'page', label: 'corporations.page_text.section', partial: 'corporation_page_text_component' },
        { id: 'members_view', label: 'corporations.focus.section', partial: 'corporation_activity_focus_component' },
        { id: 'requirements', label: 'corporations.settings.requirements_section', partial: 'corporation_requirements_settings_component' },
    ] },
    { label: 'corporations.settings.group_recruiting', sections: [
        { id: 'applications', label: 'corporations.takes_applications.section', partial: 'corporation_takes_applications_component' },
        { id: 'reddit', label: 'corporations.settings.reddit_section', partial: 'corporation_settings_component' },
        { id: 'forum', label: 'corporations.settings.forum_section', partial: 'corporation_forum_post_component' },
        { id: 'discord', label: 'corporations.settings.discord_section', partial: 'corporation_discord_component' },
        { id: 'fleet_pings', label: 'corporations.settings.fleet_pings_section', partial: 'corporation_fleet_follows_component' },
    ] },
    { label: 'corporations.settings.group_data', sections: [
        { id: 'refresh', label: 'corporations.refresh.section', partial: 'corporation_refresh_component' },
    ] },
] as const

/** Every section in list order, with its i18n key. */
export const corporation_settings_sections = () => GROUPS.flatMap((group) => [...group.sections])

/** What a round trip to Reddit or Discord's bot install brings back, for the section that reports it. */
const RETURN_PARAMS: Record<string, string[]> = {
    reddit: ['reddit', 'reddit_error'],
    discord: ['discord_bot', 'discord_bot_error'],
}

export function corporation_returned_section(params: URLSearchParams): string | null {
    return Object.keys(RETURN_PARAMS).find((section) => RETURN_PARAMS[section].some((key) => params.has(key))) ?? null
}

interface CorporationSettingsNavOptions {
    corporation:    { corporation_id: number, corporation_name: string, requirements?: unknown[] | null };
    /** The page's own query string. */
    params:         URLSearchParams;
    href:           (section: string) => string;
}

export function corporation_settings_groups(
    t: ReturnType<typeof i18n>['t'],
    translatePath: (path: string) => string,
    { corporation, params, href }: CorporationSettingsNavOptions,
): SettingsNavGroup[] {
    const partial_url = (section: string, partial: string) => {
        const query = new URLSearchParams({ corporation_id: String(corporation.corporation_id) })
        if (section === 'reddit') query.set('corporation', corporation_slug(corporation.corporation_name))
        for (const key of RETURN_PARAMS[section] ?? []) {
            const value = params.get(key)
            if (value) query.set(key, value)
        }
        return translatePath(`/partials/${partial}/?${query}`)
    }

    return GROUPS.map((group) => ({
        label: t(group.label),
        items: group.sections.map((section) => ({
            id: section.id,
            label: t(section.label),
            href: href(section.id),
            url: partial_url(section.id, section.partial),
            flag: section.id === 'requirements' && (corporation.requirements ?? []).length === 0
                ? t('corporations.settings.flag_not_set')
                : undefined,
        })),
    }))
}
