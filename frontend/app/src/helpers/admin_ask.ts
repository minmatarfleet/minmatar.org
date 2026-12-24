/**
 * "Ask Claude" on Admin's screens (#3844): the screens where one sentence
 * saves many clicks, each with the assistant tool that makes the change
 * (backend/agent_access/pilot.py). The line shows only while that tool works
 * for this person. Screens left out on purpose: docs/design/admin/README.md.
 */
import type { TranslationKey } from '@helpers/i18n'
import type { AdminCurrent } from '@helpers/admin'
import type { ManageScreenKey } from '@helpers/manage'

export interface AdminAsk {
    tool:    string;
    /** A request to show as the field's hint. */
    example: TranslationKey;
}

const SCREEN_ASKS: Partial<Record<ManageScreenKey, AdminAsk>> = {
    campaigns:         { tool: 'change_campaign_details', example: 'admin.ask_example_campaigns' },
    doctrines:         { tool: 'propose_doctrine_change', example: 'admin.ask_example_doctrines' },
    srp_amounts:       { tool: 'change_srp_amount', example: 'admin.ask_example_srp_amounts' },
    freight_routes:    { tool: 'change_freight', example: 'admin.ask_example_freight_routes' },
    industry_settings: { tool: 'change_product_strategy', example: 'admin.ask_example_industry_settings' },
    guides:            { tool: 'change_guide', example: 'admin.ask_example_guides' },
    skillsets:         { tool: 'change_skillset', example: 'admin.ask_example_skillsets' },
    help_tickets:      { tool: 'change_help_category', example: 'admin.ask_example_help_tickets' },
}

/** What to ask on the open screen, or null for a screen without the line. */
export function admin_ask({ screen, corporation_id, tribe_group_id, section }: AdminCurrent): AdminAsk | null {
    if (screen) return SCREEN_ASKS[screen] ?? null
    if (section !== 'requirements') return null
    if (corporation_id) return { tool: 'change_corporation_requirement', example: 'admin.ask_example_corporation' }
    if (tribe_group_id) return { tool: 'change_group_requirement', example: 'admin.ask_example_tribe_group' }
    return null
}

/**
 * A new Claude chat with this typed in; the person sends it. claude.ai rather
 * than claude://, which does nothing on a computer without the desktop app.
 */
export const claude_chat_url = (request: string): string =>
    `https://claude.ai/new?q=${encodeURIComponent(request)}`
