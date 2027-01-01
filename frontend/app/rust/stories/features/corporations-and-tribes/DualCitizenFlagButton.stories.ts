import { expect, userEvent, waitFor, within } from 'storybook/test'
import DualCitizenFlagButton from '@components/blocks/DualCitizenFlagButton.astro'

export default {
    title: 'Features/Corporations and tribes/DualCitizenFlagButton',
    component: DualCitizenFlagButton,
    parameters: {
        docs: {
            description: {
                component: 'Flags a pilot as a dual citizen, with how the leader knows, or says they aren\'t one. On the corp Members tab, and as a quiet link on an application. How it works: `docs/dual-citizens.md`.',
            },
        },
    },
    argTypes: {
        name: { control: 'text', description: 'The pilot, named in the pop-up.' },
        flagged: { control: 'boolean', description: 'They are flagged, so the button removes it.' },
        reason_hint: { control: 'text', description: 'Who reads the reason.' },
        flag: { control: 'object', description: 'htmx attributes of the form that flags them.' },
        remove: { control: 'object', description: 'htmx attributes of the form that removes the flag.' },
        link: { control: 'boolean', description: 'A quiet link instead of a button.' },
    },
    args: {
        name: 'Torvin Hale',
        flagged: false,
        reason_hint: 'Only leaders and recruiters see this.',
        flag: { 'hx-post': '/partials/example/?action=flag_dual_citizen' },
        remove: { 'hx-post': '/partials/example/?action=remove_dual_citizen' },
    },
}

type Play = { canvasElement: HTMLElement }

const open = async ({ canvasElement }: Play, label: string) => {
    await userEvent.click(within(canvasElement).getAllByText(label)[0])
    return within(canvasElement.ownerDocument.body)
}

export const Flag = {
    play: async (context: Play) => {
        const page = await open(context, 'Flag as dual citizen')
        await waitFor(() => expect(page.getByRole('heading', { name: 'Is Torvin Hale a dual citizen?' })).toBeVisible())
        await expect(page.getByLabelText(/How do you know/)).toBeRequired()
    },
}

export const Remove = {
    args: { flagged: true },
    play: async (context: Play) => {
        const page = await open(context, 'Not a dual citizen')
        await waitFor(() => expect(page.getByRole('heading', { name: "Torvin Hale isn't a dual citizen?" })).toBeVisible())
        await expect(page.queryByLabelText(/How do you know/)).toBeNull()
    },
}

export const Link = {
    args: { link: true },
    play: async (context: Play) => {
        const page = await open(context, 'Flag as dual citizen')
        await waitFor(() => expect(page.getByText('Only leaders and recruiters see this.')).toBeVisible())
    },
}
