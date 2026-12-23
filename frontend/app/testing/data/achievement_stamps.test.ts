import { existsSync } from 'node:fs'
import { expect, test } from 'vitest'
import {
    award_image, card_image, deployment_cover, deployment_image, header_stamps, ordinal, pilot_cover, role_image,
    sheets_side_by_side, sorted_deployments, stamp_count, weekly_top_image,
} from '@/data/achievements/stamps'
import { few_stamps, new_pilot, veteran } from '../../rust/fixtures/features/achievements'

const DEPLOYMENTS = ['providence-2nd-war', 'aldodan-yc128', 'siege-of-auga', 'etherium-reach', 'providence-1st-war', 'scalding-pass']
const ROLES = ['fleet-command', 'damage', 'logi', 'support', 'disruption', 'capacitor', 'ewar']
const PAPERS = ['first', 'standard', 'bronze', 'silver', 'gold', 'platinum'] as const
const TOPS = ['solo', 'small-gang', 'fleet', 'fc', 'support', 'capital']

test('every stamp the API can send has a picture', () => {
    const images = [
        ...DEPLOYMENTS.flatMap((code) => [deployment_image(code, 10), deployment_image(code, 11), deployment_cover(code)]),
        ...['top_scorer', 'plexer', 'ever_present'].map(award_image),
        ...ROLES.flatMap((role) => PAPERS.map((paper) => role_image({ role, paper, fleets: 1 } as never))),
        ...TOPS.flatMap((code) => [1, 2].map((wins) => weekly_top_image({ code, wins } as never))),
        ...['pulse', 'support', 'combat', 'supply'].map((tribe) => card_image({ kind: 'tribe_chief', name: '', tribe })),
        card_image({ kind: 'strategic_fc', name: '', tribe: '' }),
        deployment_cover(),
    ]

    expect(images.filter((image) => !existsSync(`public${image}`))).toEqual([])
})

test('gold is the top ten, and gold stamps come first', () => {
    expect(deployment_image('siege-of-auga', 10)).toContain('-gold')
    expect(deployment_image('siege-of-auga', 11)).not.toContain('-gold')
    expect(sorted_deployments(veteran.deployments).map((row) => row.code)).toEqual(['siege-of-auga', 'providence-2nd-war', 'etherium-reach'])
})

test('the header has the two best roles and the best deployment', () => {
    expect(header_stamps(veteran).map((stamp) => stamp.code)).toEqual(['damage', 'fleet-command', 'siege-of-auga'])
    expect(header_stamps(few_stamps).map((stamp) => stamp.code)).toEqual(['damage', 'providence-2nd-war'])
    expect(header_stamps({ ...veteran, roles: [] })).toHaveLength(3)
    expect(header_stamps({ ...veteran, deployments: [] }).map((stamp) => stamp.code)).toEqual(['damage', 'fleet-command', 'logi'])
    expect(header_stamps(new_pilot)).toEqual([])
})

test('the cover is where the pilot fought most', () => {
    expect(pilot_cover(veteran)).toBe('/images/providence-campaign.webp')
    expect(pilot_cover(new_pilot)).toBe('/images/account-cover.jpg')
    expect(pilot_cover(null)).toBe('/images/account-cover.jpg')
})

test('two short sheets share a row, anything else does not', () => {
    expect(sheets_side_by_side(few_stamps)).toBe(true)
    expect(sheets_side_by_side({ ...few_stamps, roles: [] })).toBe(false)
    expect(sheets_side_by_side(veteran)).toBe(false)
    expect(stamp_count(veteran)).toBe(10)
})

test('ordinals', () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 102].map(ordinal)).toEqual(['1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '102nd'])
})
