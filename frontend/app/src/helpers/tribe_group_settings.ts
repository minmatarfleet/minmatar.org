/**
 * The group page's Settings tab: each section (Discord, Publishing) saves on
 * its own, so each builds only its part of TribeGroupPublishingPatch.
 */
import type {
    PublishingKind,
    PublishingPolicy,
    TribeGroupPublishing,
    TribeGroupPublishingPatch,
} from '@dtypes/api.minmatar.org'

export type TribeGroupSettingsSection = 'discord' | 'publishing' | 'membership' | 'requirements' | 'ranks' | 'external_guild' | 'about' | 'rules' | 'grants' | 'locks' | 'log'

const SETTINGS_SECTIONS: TribeGroupSettingsSection[] = ['discord', 'publishing', 'membership', 'requirements', 'ranks', 'external_guild', 'about', 'rules', 'grants', 'locks', 'log']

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
    const channel = String(form.get('discord_channel_id') ?? '').trim()
    const patch: TribeGroupPublishingPatch = {
        discord_channel_id: (/^\d+$/.test(channel) ? channel : null) as unknown as number | null,
    }
    if (form.get('freight_posts') === 'on') {
        patch.freight_contract_alerts = form.get('freight_contract_alerts') === 'on'
        patch.freight_daily_summary = form.get('freight_daily_summary') === 'on'
    }
    if (form.get('intel_posts') === 'on')
        patch.intel_task_alerts = form.get('intel_task_alerts') === 'on'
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
