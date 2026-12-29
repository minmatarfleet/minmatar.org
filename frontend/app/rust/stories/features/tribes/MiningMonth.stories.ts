import { expect } from 'storybook/test'
import MiningMonth from '@components/blocks/tribe_activity/MiningMonth.astro'
import { mining_member } from '../../../fixtures/features/mining'

export default {
    title: 'Features/Tribes/MiningMonth',
    component: MiningMonth,
    parameters: {
        docs: {
            description: {
                component: "The Mining group's Activity tab: the month's goal, your part in it, the next fleet and who did what. Roster viewers see names; others see the totals.",
            },
        },
    },
    args: {
        data: mining_member,
        months: ['2026-11', '2026-12'],
        page_path: '/alliance/tribes/2/6',
        today: '2026-12-25',
    },
}

type Play = { canvasElement: HTMLElement }
const text = (canvas: HTMLElement) => canvas.textContent?.replace(/\s+/g, ' ') ?? ''
const you = mining_member.you!

export const Member = {
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('112.7M of 220M m³')
        await expect(text(canvasElement)).toContain('107.3M m³ to go · 6 days left')
        await expect(text(canvasElement)).toContain('600k more beats your November · 4 fleets joined')
        await expect(text(canvasElement)).toContain('Anka Threll')
        await expect(canvasElement.querySelectorAll('.mining-list__row--you').length).toBe(4)
    },
}

export const Guest = {
    args: { data: { ...mining_member, you: null, lists: null, next_fleet: null }, login_href: '/redirects/auth_init' },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('Members see who mined what.')
        await expect(text(canvasElement)).toContain('Sign in to apply')
        await expect(text(canvasElement)).not.toContain('Vex Harkonen')
    },
}

export const FirstOfTheMonth = {
    args: {
        today: '2026-12-01',
        data: {
            ...mining_member, total_m3: 0, next_fleet: null,
            you: { ...you, mined_m3: 0, fleets_joined: 0, places: { mined: null, buyback: null, fleets_led: null } },
            lists: { mined: [], buyback: [], fleets_led: [], improved: [], first_fleet: [] },
        },
    },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('0 of 220M m³')
        await expect(text(canvasElement)).toContain('30 days left')
        await expect(canvasElement.querySelectorAll('.mining-list__row').length).toBe(0)
    },
}

export const GoalPassed = {
    args: { today: '2026-12-29', data: { ...mining_member, total_m3: 241_300_000 } },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('Goal reached · 2 days left')
    },
}

export const NoMiningAccess = {
    args: {
        grant_href: '/add',
        data: { ...mining_member, you: { ...you, has_mining_access: false } },
    },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('Your mining isn’t counted')
        await expect(text(canvasElement)).toContain('Grant Industry access')
    },
}

export const CharacterNotCounted = {
    args: {
        data: { ...mining_member, you: { ...you, mined_m3: 12_600_000, characters_counted: 5, characters_total: 6, uncounted_names: ['Korr Dathan'] } },
    },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('Past your November')
        await expect(text(canvasElement)).toContain('5 of 6 characters counted')
        await expect(text(canvasElement)).toContain('Not counted: Korr Dathan.')
    },
}

export const NoGoal = {
    args: { data: { ...mining_member, goal: null } },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('Tribe total')
        await expect(text(canvasElement)).toContain('87.1M m³ by this day in November')
    },
}

export const LastMonth = {
    args: { data: { ...mining_member, month: '2026-11', total_m3: 190_000_000 } },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('30M m³ to go')
        await expect(text(canvasElement)).not.toContain('days left')
        await expect(text(canvasElement)).not.toContain('Next mining fleet')
        await expect(text(canvasElement)).toContain('600k short of your October')
    },
}

export const Warming = {
    args: { data: { ...mining_member, warming: true, you: null, lists: null, next_fleet: null } },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement.querySelector('[role="status"]')).not.toBeNull()
        await expect(text(canvasElement)).not.toContain('112.7M')
    },
}

export const GoalWaiting = {
    args: { unconfirmed_month: '2027-01', review_href: '/alliance/tribes/2/6?section=goal#chiefs' },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('January goal not confirmed')
        await expect(canvasElement.querySelector('a[href$="?section=goal#chiefs"]')?.textContent).toContain('Review goal')
    },
}

export const LastMonthWithoutGoal = {
    args: { data: { ...mining_member, month: '2026-11', goal: null } },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('87.1M m³ in October')
        await expect(text(canvasElement)).not.toContain('by this day')
    },
}

export const RosterViewerNotInGroup = {
    args: { data: { ...mining_member, you: null, lists: { ...mining_member.lists!, buyback: null } } },
    play: async ({ canvasElement }: Play) => {
        await expect(text(canvasElement)).toContain('Ore mined')
        await expect(text(canvasElement)).not.toContain('Sold to buyback')
    },
}
