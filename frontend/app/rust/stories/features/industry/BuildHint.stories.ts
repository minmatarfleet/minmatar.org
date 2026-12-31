import { expect, within } from 'storybook/test'
import BuildHint from '@components/blocks/build_planner/BuildHint.astro'
import { build_choice, build_help, build_refining_choice, build_sizes } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/BuildHint',
    component: BuildHint,
    parameters: {
        docs: {
            description: {
                component: 'One way to earn more, beside the profit in `BuildHeader`: a batch size that wastes less, or help refining, whichever adds more. `build_improvements_component` loads it after the page.',
            },
        },
    },
    argTypes: {
        choice: { control: 'object', description: 'What the address asks for, with its amount.' },
        improvements: { control: 'object', description: 'What `get_build_improvements()` returned. Renders nothing without a suggestion.' },
    },
    args: { choice: build_choice, improvements: build_sizes },
}

/** Opens the sizes, the suggested one picked (the dialog needs the page's layout, so the e2e spec opens it). */
export const BatchSize = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: /25 wastes less/ })).toHaveTextContent('+1M ISK each')
    },
}

/** Low refining skills cost more than any batch size would save. Not shown on the Refining tab, which it leads to. */
export const HelpRefining = {
    args: { choice: { ...build_refining_choice, tab: 'where' }, improvements: build_help },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: /Get help refining/ })).toHaveAttribute('href', expect.stringContaining('tab=refining'))
    },
}
