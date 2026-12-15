import { describe, expect, it } from 'vitest'
import { campaign_sides, sides_with_pilots } from '@helpers/campaign_sides'
import type { CampaignActivePilots, CampaignParty } from '@dtypes/api.minmatar.org'

const party = (id: number, side: CampaignParty['side'], name: string) => ({ id, side, name, kind: 'alliance', alliance_id: id }) as CampaignParty

const parties = [party(1, 'enemy', 'Bravo'), party(2, 'enemy', 'Alpha'), party(3, 'enemy', 'Charlie'), party(4, 'ally', 'Delta')]

describe('sides_with_pilots', () => {
    it('sorts each side busiest first and carries the side totals', () => {
        const active = {
            ready: true,
            days: 30,
            sides: { enemy: 12, ally: 4, third_party: 0 },
            parties: [{ party_id: 3, pilots: 9 }, { party_id: 1, pilots: 5 }, { party_id: 4, pilots: 4 }],
        } as CampaignActivePilots
        const [enemy, ally, third] = sides_with_pilots(campaign_sides(parties), active)
        expect(enemy.parties.map((row) => row.name)).toEqual(['Charlie', 'Bravo', 'Alpha'])
        expect(enemy.pilots).toBe(12)
        expect(enemy.party_pilots?.get(2)).toBeUndefined()
        expect(ally.pilots).toBe(4)
        expect(third.pilots).toBe(0)
    })

    it('shows no counts until the first count exists', () => {
        const [enemy] = sides_with_pilots(campaign_sides(parties), { ready: false } as CampaignActivePilots)
        expect(enemy.pilots).toBeNull()
        expect(enemy.parties.map((row) => row.name)).toEqual(['Bravo', 'Alpha', 'Charlie'])
        expect(sides_with_pilots(campaign_sides(parties), null)[0].party_pilots).toBeNull()
    })
})
