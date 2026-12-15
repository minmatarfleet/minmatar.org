/** A campaign's parties grouped by side, for the header and the card. */
import type { CampaignActivePilots, CampaignParty } from '@dtypes/api.minmatar.org'
import { get_alliance_logo, get_corporation_logo, get_player_icon } from '@helpers/eve_image'

export type CampaignSide = 'enemy' | 'ally' | 'third_party'

export const CAMPAIGN_SIDES: { side: CampaignSide; label_key: 'campaigns.parties.enemies' | 'campaigns.parties.allies' | 'campaigns.parties.third_parties' }[] = [
    { side: 'enemy', label_key: 'campaigns.parties.enemies' },
    { side: 'ally', label_key: 'campaigns.parties.allies' },
    { side: 'third_party', label_key: 'campaigns.parties.third_parties' },
]

/** Hostiles, Allies and Third parties, in that order. Third parties always shows on the full view so it can be filled. */
export function campaign_sides(parties: CampaignParty[]) {
    return CAMPAIGN_SIDES.map(({ side, label_key }) => ({
        side,
        label_key,
        parties: parties.filter((party) => party.side === side),
    }))
}

/** A short ticker when there is one, else the name. */
export function party_label(party: { ticker?: string | null; name: string }): string {
    const ticker = (party.ticker || '').trim()
    if (ticker && /^[A-Za-z0-9._ -]{2,6}$/.test(ticker))
        return ticker
    return party.name
}

export function party_logo(party: CampaignParty): string | null {
    if (party.alliance_id) return get_alliance_logo(party.alliance_id, 32)
    if (party.corporation_id) return get_corporation_logo(party.corporation_id, 32)
    if (party.character_id) return get_player_icon(party.character_id, 32)
    return null
}

/**
 * Active pilots (last 30 days) per side and per party, from
 * `/api/campaigns/<slug>/active-pilots`; null until the first count exists.
 * Parties are sorted busiest first, then by name.
 */
export function sides_with_pilots(sides: ReturnType<typeof campaign_sides>, active: CampaignActivePilots | null) {
    if (!active?.ready) return sides.map((side) => ({ ...side, pilots: null, party_pilots: null }))
    const by_party = new Map(active.parties.map((row) => [row.party_id, row.pilots]))
    return sides.map((side) => {
        const parties = [...side.parties].sort((a, b) =>
            (by_party.get(b.id) ?? 0) - (by_party.get(a.id) ?? 0) || a.name.localeCompare(b.name))
        return {
            ...side,
            parties,
            pilots: active.sides[side.side] ?? 0,
            party_pilots: by_party as Map<number, number> | null,
        }
    })
}
