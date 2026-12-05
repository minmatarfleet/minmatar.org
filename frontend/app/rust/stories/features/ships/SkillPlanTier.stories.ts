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
                component: 'One tier of a fit\'s skill plan, shown on the FittingView\'s Skill plan tab (a Fleet Roles ship card\'s "View skill plan"). Minimum is what a new character needs to fly the fit in a fleet: the skills to sit in the hull ("Fly it") and fit every module ("Fit it"), the core skillset (Magic 14) and the support skills the capability engine counts as core. Optimal is the further levels worth training. Each skill shows once, at the level the plan takes it to; "Copy to EVE" copies every level in an order EVE\'s skill queue accepts. The data comes from `GET /api/fittings/{id}/skill-plan`.',
            },
        },
    },
    argTypes: {
        tier: { control: 'object', description: 'The tier (`SkillPlanTier`): days, skills with their group, and the EVE queue text.' },
        kind: { control: 'inline-radio', options: ['minimum', 'optimal'], description: 'Which tier, for the days line.' },
        id: { control: 'text', description: 'Unique per page, for the copy button.' },
        core_skillset: { control: 'text', description: 'The core skillset\'s name, the heading of its group.' },
    },
    args: { tier: skill_plan_minimum, kind: 'minimum', id: 'story-minimum', core_skillset: 'Magic 14' },
}

export const Minimum = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('42 days from a new character')).toBeVisible()
        for (const heading of ['Fly it', 'Fit it', 'Magic 14', 'Support'])
            await expect(view.getByRole('heading', { name: heading })).toBeVisible()
        await expect(view.getByText('CPU Management')).toBeVisible()
        await expect(canvasElement.querySelectorAll('li').length).toBe(10)
        await expect(view.getByText('Copy to EVE')).toBeVisible()
    },
}

export const Optimal = {
    args: { tier: skill_plan_optimal, kind: 'optimal', id: 'story-optimal' },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('97 more days after Minimum')).toBeVisible()
        await expect(view.queryByRole('heading', { name: 'Magic 14' })).toBeNull()
        const copy = canvasElement.querySelector('textarea') as HTMLTextAreaElement
        await expect(copy.value || copy.textContent).toContain('Gallente Cruiser V')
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
