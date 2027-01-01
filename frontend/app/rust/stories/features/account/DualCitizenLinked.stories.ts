import { expect, userEvent, waitFor, within } from 'storybook/test'
import DualCitizenLinked from '@components/blocks/DualCitizenLinked.astro'
import { dual_citizen_linked_character } from '../../../fixtures/features/account'

export default {
    title: 'Features/Account/DualCitizenLinked',
    component: DualCitizenLinked,
    parameters: {
        docs: {
            description: {
                component: 'On `/account/`, under the characters, once a flagged pilot has a dual citizen character. A leader may have linked it for them, so they can still say they aren\'t one. How it works: `docs/dual-citizens.md`.',
            },
        },
    },
    argTypes: {
        character: { control: 'object', description: 'The linked character, as the API sends it.' },
        answered: { control: 'boolean', description: 'They said they aren\'t a dual citizen, and their CEO has to check.' },
        error: { control: 'text', description: 'What the site answered to the button here.' },
    },
    args: { character: dual_citizen_linked_character, answered: false },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement).toHaveTextContent('Ivo Marr is your dual citizen character.')
        await userEvent.click(within(canvasElement).getByText("I'm not a dual citizen"))
        const page = within(canvasElement.ownerDocument.body)
        await waitFor(() => expect(page.getByLabelText('What did we get wrong?')).toBeVisible())
    },
}

export const Answered = {
    args: { answered: true },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement).toHaveTextContent('Your CEO will check.')
        await expect(within(canvasElement).queryByText("I'm not a dual citizen")).toBeNull()
    },
}
