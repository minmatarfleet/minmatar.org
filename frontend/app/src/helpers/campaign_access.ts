import type { CampaignDetail } from '@dtypes/api.minmatar.org'
import { can, type GateContext } from '@helpers/gates'
import { get_campaign } from '@helpers/api.minmatar.org/campaigns'

/** Slugs and public keys: lowercase letters, digits and dashes. */
const CAMPAIGN_KEY = /^[a-z0-9-]+$/

/** Whether `slug` is shaped like a campaign slug, so it is safe to put in an API path. */
export function is_campaign_key(slug:string | null | undefined):slug is string {
    return Boolean(slug) && CAMPAIGN_KEY.test(slug as string)
}

/**
 * Campaign pages and partials: the `campaigns.view` gate, or the campaign's
 * own API saying this viewer is on its Ally side (`viewer_ally`). Pilots of
 * an allied alliance or corporation read a disclosed campaign as members do.
 *
 * Pass the campaign when it is already fetched; otherwise it is fetched only
 * for viewers without the gate.
 */
export async function can_view_campaign(
    gates:GateContext,
    slug:string | null,
    auth_token:string | false,
    campaign?:CampaignDetail | null,
):Promise<boolean> {
    if (can(gates, 'campaigns.view')) return true
    if (campaign !== undefined) return campaign?.viewer_ally === true
    if (!is_campaign_key(slug) || !auth_token) return false

    try {
        return (await get_campaign(encodeURIComponent(slug), auth_token)).viewer_ally === true
    } catch {
        return false
    }
}
