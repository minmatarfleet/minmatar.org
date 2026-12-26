import { expect, within } from 'storybook/test'
import SkillPlanTier from '@components/blocks/SkillPlanTier.astro'
import type { PlayArgs } from './_helpers'
import { skill_plan_empty, skill_plan_minimum, skill_plan_optimal } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/SkillPlanTier',
    component: SkillPlanTier,
    parameters: {
        docs: {
            description: {
                component: 'One tier of a fit\'s skill plan, shown by `FittingSkillPlan` on an opened fit\'s Skill plan tab (a Fleet Roles ship card\'s "View skill plan"). Minimum is what a new character needs to fly the fit in a fleet: the skills to sit in the hull ("Fly it") and fit every module ("Fit it"), the core skillset (Magic 14) and the support skills the capability engine counts as core. Optimal is the further levels worth training. Each skill shows once, at the level the plan takes it to; "Copy skill plan" copies every level in an order EVE\'s skill queue accepts. The data comes from `GET /api/fittings/{id}/skill-plan`.',
            },
        },
    },
    argTypes: {
        tier: { control: 'object', description: 'The tier (`SkillPlanTier`): skill points, days, skills with their group, and the EVE queue text.' },
        kind: { control: 'inline-radio', options: ['minimum', 'optimal'], description: 'Which tier, for the skill points line.' },
        id: { control: 'text', description: 'Unique per page, for the copy button.' },
        core_skillset: { control: 'text', description: 'The core skillset\'s name, the heading of its group.' },
        for_pilot: { control: 'boolean', description: 'What one pilot has left, so it also says how long that trains.' },
        empty_title: { control: 'text', description: 'What it says with nothing to train.' },
    },
    args: { tier: skill_plan_minimum, kind: 'minimum', id: 'story-minimum', core_skillset: 'Magic 14' },
}

export const Minimum = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('2,246,400 SP')).toBeVisible()
        for (const heading of ['Fly it', 'Fit it', 'Magic 14', 'Support'])
            await expect(view.getByRole('heading', { name: heading })).toBeVisible()
        await expect(view.getByText('CPU Management')).toBeVisible()
        await expect(canvasElement.querySelectorAll('li').length).toBe(10)
        await expect(view.getByText('Copy skill plan')).toBeVisible()
    },
}

export const Optimal = {
    args: { tier: skill_plan_optimal, kind: 'optimal', id: 'story-optimal' },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('5,194,800 more SP after Minimum')).toBeVisible()
        await expect(view.queryByRole('heading', { name: 'Magic 14' })).toBeNull()
        const copy = canvasElement.querySelector('textarea') as HTMLTextAreaElement
        await expect(copy.value || copy.textContent).toContain('Gallente Cruiser V')
    },
}

export const ForPilot = {
    name: 'What a pilot has left',
    args: { for_pilot: true },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('2,246,400 SP, 42 days')).toBeVisible()
    },
}

export const NothingMore = {
    name: 'Optimal adds nothing',
    args: { tier: skill_plan_empty, kind: 'optimal', id: 'story-empty' },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Minimum covers it')).toBeVisible()
        await expect(canvasElement.querySelector('textarea')).toBeNull()
    },
}
