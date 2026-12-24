/**
 * Which picture each stamp uses, and which stamps go beside a pilot's name
 * (docs/design/pilot-achievements/README.md). The codes come from the API
 * (backend/achievements/constants.py).
 */
import type { PilotAchievements, PilotPosition } from '@dtypes/api.minmatar.org'

/** Pilots on gold paper, as TOP_PILOTS in the backend. */
export const TOP_PILOTS = 10
const HEADER_STAMPS = 3

const PAPERS = ['first', 'standard', 'bronze', 'silver', 'gold', 'platinum']

/** The art behind the page of a pilot who fought there most. */
const DEPLOYMENT_COVERS: Record<string, string> = {
    'providence-2nd-war': '/images/providence-campaign.webp',
    'providence-1st-war': '/images/providence-campaign.webp',
    'aldodan-yc128': '/images/home-amarr-cover.jpg',
    'siege-of-auga': '/images/home-auga-cover.jpg',
    'etherium-reach': '/images/etherium-campaign.webp',
    'scalding-pass': '/images/scalding-campaign.webp',
}
const DEFAULT_COVER = '/images/account-cover.jpg'

/** Three cards were drawn: a tribe without its own borrows one. */
const TRIBE_CARDS: Record<string, string> = {
    pulse: 'card-tribe-chief-pulse',
    support: 'card-tribe-chief-support',
    combat: 'card-strategic-fc',
}

type Deployment = PilotAchievements['deployments'][number]
type Role = PilotAchievements['roles'][number]
type WeeklyTop = PilotAchievements['weekly_tops'][number]

const image = (name: string) => `/images/achievements/${name}.webp`

export const is_top = (rank: number) => rank <= TOP_PILOTS
export const deployment_image = (code: string, rank: number) => image(`deployment-${code}${is_top(rank) ? '-gold' : ''}`)
export const award_image = (code: string) => image(`award-${code.replaceAll('_', '-')}`)
export const role_image = (role: Role) => image(`role-${role.role}-${role.paper}`)
export const weekly_top_image = (top: WeeklyTop) => image(`top-${top.code}${top.wins > 1 ? '-pile' : ''}`)
export const card_image = (position: PilotPosition) =>
    image(position.kind === 'strategic_fc' ? 'card-strategic-fc' : TRIBE_CARDS[position.tribe] ?? 'card-tribe-chief-support')

export const deployment_cover = (code?: string) => (code && DEPLOYMENT_COVERS[code]) || DEFAULT_COVER

/** The campaign the pilot fought in most. */
export function pilot_cover(profile: PilotAchievements | null): string {
    const most = [...(profile?.deployments ?? [])].sort((a, b) => b.days - a.days)[0]
    return deployment_cover(most?.code)
}

/** Gold stamps first; the API sends the newest deployment first. */
export const sorted_deployments = (deployments: Deployment[]) =>
    [...deployments].sort((a, b) => Number(is_top(b.rank)) - Number(is_top(a.rank)))

export const stamp_count = (profile: PilotAchievements) =>
    profile.deployments.length + profile.awards.length + profile.roles.length + profile.weekly_tops.length

export interface HeaderStamp {
    kind: 'role' | 'deployment'
    code: string
    src: string
    rank?: number
}

/**
 * The best paper from Fleet Command and the roles, and the best deployment.
 * Either fills in for the other when there is too little of it.
 */
export function header_stamps(profile: PilotAchievements): HeaderStamp[] {
    const roles = [...profile.roles]
        .sort((a, b) => PAPERS.indexOf(b.paper) - PAPERS.indexOf(a.paper) || b.fleets - a.fleets)
        .map((role): HeaderStamp => ({ kind: 'role', code: role.role, src: role_image(role) }))
    const deployments = [...profile.deployments]
        .sort((a, b) => a.rank - b.rank || b.days - a.days)
        .map((row): HeaderStamp => ({ kind: 'deployment', code: row.code, src: deployment_image(row.code, row.rank), rank: row.rank }))
    const places = Math.min(deployments.length, Math.max(1, HEADER_STAMPS - roles.length))
    return [...roles.slice(0, HEADER_STAMPS - places), ...deployments.slice(0, places)]
}

/** Two short sheets fit side by side; anything longer takes the full width. */
export const sheets_side_by_side = (profile: PilotAchievements) =>
    profile.positions.length === 0
    && profile.weekly_tops.length === 0
    && profile.roles.length > 0 && profile.roles.length <= 3
    && profile.deployments.length + profile.awards.length > 0
    && profile.deployments.length + profile.awards.length <= 3

/** 1st, 2nd, 3rd, 11th. */
export function ordinal(value: number): string {
    const suffix = { one: 'st', two: 'nd', few: 'rd' } as Record<string, string>
    return `${value}${suffix[new Intl.PluralRules('en', { type: 'ordinal' }).select(value)] ?? 'th'}`
}
