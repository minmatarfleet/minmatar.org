import { expect, userEvent, waitFor, within } from 'storybook/test'
import DualCitizenBlock from '@components/blocks/DualCitizenBlock.astro'
import { dual_citizen_asked, dual_citizen_suggested } from '../../../fixtures/features/account'

const LOGIN = '/api/eveonline/characters/add?dual_citizen=true'

export default {
    title: 'Features/Account/DualCitizenBlock',
    component: DualCitizenBlock,
    parameters: {
        docs: {
            description: {
                component: 'On `/account/`, for a pilot flagged as a dual citizen: it asks for the character they fly in their other group, until one is linked. A character already on the account is offered first. "I\'m not a dual citizen" goes to their CEO, once. How it works: `docs/dual-citizens.md`.',
            },
        },
    },
    argTypes: {
        dual_citizen: { control: 'object', description: 'The ask, as the API sends it: `suggested` is a character already on the account, `answered` means they said they aren\'t one.' },
        main_name: { control: 'text', description: 'The account\'s main, which linking never changes.' },
        login_url: { control: 'text', description: 'EVE\'s login, with public scopes only.' },
        login_error: { control: 'select', options: [null, 'ours', 'main', 'not_checked'], description: 'Why the character they just logged in with wasn\'t taken.' },
        refused_name: { control: 'text', description: 'That character, when it can\'t be the one.' },
        error: { control: 'text', description: 'What the site answered to a button in the box.' },
    },
    args: { dual_citizen: dual_citizen_asked, main_name: 'Rhea Solvan', login_url: LOGIN },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Link your dual citizen character' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Log in with EVE' })).toHaveAttribute('href', LOGIN)
        await expect(canvasElement).toHaveTextContent('Rhea Solvan stays your main.')
    },
}

export const AlreadyOnTheAccount = {
    args: { dual_citizen: dual_citizen_suggested },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Is Ivo Marr your dual citizen character?' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Yes, link it' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Sign in with another character' })).toHaveAttribute('href', LOGIN)
        await expect(canvasElement.querySelector('input[name="character_id"]')).toHaveValue('2112954534')
    },
}

export const NotOne = {
    play: async ({ canvasElement }: Play) => {
        await userEvent.click(within(canvasElement).getByText("I'm not a dual citizen"))
        const page = within(canvasElement.ownerDocument.body)
        await waitFor(() => expect(page.getByLabelText('What did we get wrong?')).toBeVisible())
    },
}

export const Answered = {
    args: { dual_citizen: { ...dual_citizen_asked, answered: true } },
    play: async ({ canvasElement }: Play) => {
        await expect(canvasElement).toHaveTextContent('Your CEO will check.')
        await expect(within(canvasElement).queryByText("I'm not a dual citizen")).toBeNull()
    },
}

export const OneOfOurs = {
    args: { login_error: 'ours', refused_name: 'Rhea Solvan' },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('Rhea Solvan is in Minmatar Fleet.')
    },
}
