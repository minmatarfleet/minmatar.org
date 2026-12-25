/**
 * The group page's Settings tab (the settings standard: one section at a
 * time). Each section saves on its own, so each builds only its part of
 * TribeGroupPublishingPatch.
 */
import type {
    PublishingKind,
    PublishingPolicy,
    TribeGroupPublishing,
    TribeGroupPublishingPatch,
} from '@dtypes/api.minmatar.org'

export type TribeGroupSettingsSection = 'chiefs' | 'discord' | 'publishing' | 'membership' | 'requirements' | 'ranks' | 'goal' | 'external_guild' | 'about' | 'rules' | 'grants' | 'locks' | 'log'

const SETTINGS_SECTIONS: TribeGroupSettingsSection[] = ['chiefs', 'discord', 'publishing', 'membership', 'requirements', 'ranks', 'goal', 'external_guild', 'about', 'rules', 'grants', 'locks', 'log']

export const PUBLISHING_KINDS: PublishingKind[] = ['post', 'fleet', 'event']
export const PUBLISHING_POLICIES: PublishingPolicy[] = ['chiefs', 'chosen', 'members']

export function parse_settings_section(value: string | null | undefined): TribeGroupSettingsSection | null {
    return SETTINGS_SECTIONS.find((section) => section === value) ?? null
}

interface FormValues {
    get(name: string): FormDataEntryValue | null;
    getAll(name: string): FormDataEntryValue[];
}

const policy = (value: FormDataEntryValue | null): PublishingPolicy =>
    PUBLISHING_POLICIES.find((item) => item === value) ?? 'chiefs'

const character_ids = (values: FormDataEntryValue[]): number[] => [
    ...new Set(values.map((value) => parseInt(String(value))).filter((id) => Number.isFinite(id) && id > 0)),
]

/**
 * Discord section: `discord_channel_id` '' means "use the tribe's channel"
 * (null). The id stays a string: snowflakes don't fit a JavaScript number and
 * the API takes digit strings. The freight group's form also carries
 * `freight_posts` and its two switches, and the intel group's `intel_posts`
 * and its switch; other groups never send them.
 */
export function discord_settings_patch(form: FormValues): TribeGroupPublishingPatch {
    const patch: TribeGroupPublishingPatch = {}
    // Only superusers get the picker. A form without it leaves the channel alone.
    if (form.get('discord_channel_id') !== null) {
        const channel = String(form.get('discord_channel_id')).trim()
        patch.discord_channel_id = (/^\d+$/.test(channel) ? channel : null) as unknown as number | null
    }
    if (form.get('freight_posts') === 'on') {
        patch.freight_contract_alerts = form.get('freight_contract_alerts') === 'on'
        patch.freight_daily_summary = form.get('freight_daily_summary') === 'on'
    }
    // The daily roundup (docs/tribes/group-fleet-roundup.md): only when the
    // form has its fields, so a form without them changes nothing.
    if (form.get('roundup_hour') !== null) {
        patch.roundup_enabled = form.get('roundup_enabled') === 'on'
        const hour = String(form.get('roundup_hour')).trim()
        if (/^\d{1,2}$/.test(hour) && parseInt(hour) <= 23)
            patch.roundup_hour = parseInt(hour)
    }
    return patch
}

/** The roundup's hour picker: 00:00 to 23:00 EVE. */
export const ROUNDUP_HOURS = Array.from({ length: 24 }, (_, hour) => ({
    value: hour,
    label: `${String(hour).padStart(2, '0')}:00`,
}))

/**
 * Publishing section: the three policies (`post_policy`, ...), the chosen
 * pilots (`post_publishers`, ... repeated) and the two switches. Chosen pilots
 * are only sent with the "chiefs and chosen pilots" policy, so switching away
 * and back keeps the list.
 */
export function publishing_settings_patch(form: FormValues): TribeGroupPublishingPatch {
    const patch: TribeGroupPublishingPatch = {
        track_mining_by_default: form.get('track_mining_by_default') === 'on',
    }
    // The fleets, events, open fleets and alliance posts switches are a
    // superuser's (tribes.configure, the Rules section): this form never
    // sends them, so a chief can't flip one by leaving it out.
    for (const kind of PUBLISHING_KINDS) {
        const chosen = policy(form.get(`${kind}_policy`))
        patch[`${kind}_policy`] = chosen
        if (chosen === 'chosen')
            patch[`${kind}_publisher_character_ids`] = character_ids(form.getAll(`${kind}_publishers`))
    }
    return patch
}

/** Membership section: the welcome note each approval starts from. */
export function membership_settings_patch(form: FormValues): TribeGroupPublishingPatch {
    return { welcome_note: String(form.get('welcome_note') ?? '').trim().slice(0, 1000) }
}

export function policy_of(settings: TribeGroupPublishing, kind: PublishingKind): PublishingPolicy {
    return settings[`${kind}_policy`]
}

export function publishers_of(settings: TribeGroupPublishing, kind: PublishingKind) {
    return settings[`${kind}_publishers`]
}

/** A Settings tab section: the partial's sections plus the fleet pings follows. */
export type TribeGroupSettingsNavId = TribeGroupSettingsSection | 'fleet_pings'

/** The section names in the list, by i18n key. */
export const TRIBE_GROUP_SECTION_LABELS = {
    about: 'tribes.settings.nav.about',
    chiefs: 'tribes.settings.nav.chiefs',
    requirements: 'tribes.settings.nav.requirements',
    ranks: 'tribes.settings.nav.ranks',
    goal: 'tribes.settings.nav.goal',
    discord: 'tribes.settings.nav.discord_channel',
    external_guild: 'tribes.settings.nav.external_guild',
    fleet_pings: 'tribes.settings.nav.fleet_pings',
    membership: 'tribes.settings.nav.membership',
    publishing: 'tribes.settings.nav.publishing',
    rules: 'tribes.settings.nav.rules',
    grants: 'tribes.settings.nav.grants',
    locks: 'tribes.settings.nav.locks',
    log: 'tribes.settings.nav.log',
} as const satisfies Record<TribeGroupSettingsNavId, string>

/** The partial a section loads from, before the language is added. */
export function tribe_group_section_partial(section: TribeGroupSettingsNavId, group: { tribe_id: number, id: number, name: string }): string {
    if (section === 'fleet_pings')
        return `/partials/tribe_group_corporation_follows_component/?${new URLSearchParams({
            tribe_id: String(group.tribe_id),
            group_id: String(group.id),
            group_name: group.name,
        })}`
    return `/partials/tribe_group_settings_component/?section=${section}&tribe_id=${group.tribe_id}&group_id=${group.id}`
}

export interface TribeGroupSettingsAccess {
    /** Leads the group (the API's can_manage). */
    can_manage:             boolean;
    /** The People Team: ranks and the second server without leading. */
    can_manage_structure:   boolean;
    /** Superusers: join rules, member features, locks and the log. */
    can_configure:          boolean;
    /** Sets or appoints chiefs. */
    can_seat_chiefs:        boolean;
    /** The group sets a monthly goal (Mining). */
    has_goal?:              boolean;
}

export interface TribeGroupSettingsNavGroup {
    id:         'profile' | 'discord' | 'members' | 'superuser';
    sections:   TribeGroupSettingsNavId[];
}

/**
 * The Settings tab's section list for one viewer, grouped as on the
 * corporation Settings tab. Groups with no section for the viewer are left out.
 */
export function tribe_group_settings_nav(access: TribeGroupSettingsAccess): TribeGroupSettingsNavGroup[] {
    const { can_manage, can_manage_structure, can_configure, can_seat_chiefs, has_goal = false } = access
    const structure = can_manage || can_manage_structure
    const groups: TribeGroupSettingsNavGroup[] = [
        { id: 'profile', sections: [
            ...(can_manage ? ['about' as const] : []),
            ...(can_manage || can_seat_chiefs || can_manage_structure || can_configure ? ['chiefs' as const] : []),
            ...(can_manage ? ['requirements' as const] : []),
            ...(structure ? ['ranks' as const] : []),
            ...(can_manage && has_goal ? ['goal' as const] : []),
        ] },
        { id: 'discord', sections: [
            ...(can_manage ? ['discord' as const] : []),
            ...(structure ? ['external_guild' as const] : []),
            ...(can_manage ? ['fleet_pings' as const] : []),
        ] },
        { id: 'members', sections: can_manage ? ['membership', 'publishing'] : [] },
        { id: 'superuser', sections: can_configure ? ['rules', 'grants', 'locks', 'log'] : [] },
    ]
    return groups.filter((group) => group.sections.length > 0)
}
