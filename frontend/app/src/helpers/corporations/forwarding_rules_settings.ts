/**
 * Settings > Fleet pings: the channels of the corporation's Discord that get
 * the fleet schedule and start pings (#3556).
 */
import type { ui } from '@i18n/ui'

type UiKey = keyof typeof ui['en']

export const RULE_EVENTS = ['fleet_schedule', 'fleet_ping'] as const
export type RuleEvent = typeof RULE_EVENTS[number]

export function parse_rule_event(value: unknown): RuleEvent | null {
    return RULE_EVENTS.find((event) => event === value) ?? null
}

// Codes from the backend's eveonline.helpers.corporations.forwarding_rules.
const ERRORS: Record<string, UiKey> = {
    not_eligible: 'corporations.channel_posts.error_not_eligible',
    not_connected: 'corporations.fleet_pings.error_not_connected',
    unknown_channel: 'corporations.fleet_pings.error_unknown_channel',
    discord_unreachable: 'corporations.fleet_pings.error_discord_unreachable',
    cant_post: 'corporations.fleet_pings.warning_cant_post',
}

export function rule_error_key(code: string): UiKey {
    return ERRORS[code] ?? 'corporations.settings.error_save'
}

export function exposure_reason_key(reason: string): UiKey {
    return reason === 'not_alliance'
        ? 'corporations.channel_posts.reason_not_alliance'
        : 'corporations.channel_posts.reason_not_linked'
}
