import { expect, within } from 'storybook/test'
import PageHelp from '@components/page/PageHelp.astro'

export default {
    title: 'Page/PageHelp',
    component: PageHelp,
    parameters: {
        docs: {
            description: {
                component: [
                    'The `?` beside a page title (#3619): a round button that opens the page\'s help in a dialog, in place of a "Learn more" button in the header.',
                    'Pass the help in the `dialog` slot and any buttons in `footer`, as with `DialogButton`. `label` is the button\'s accessible name and tooltip ("Learn more" by default). Put it in `PageHeading`\'s `help` slot.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        label: { control: 'text', description: 'Accessible name and tooltip.' },
        width: { control: 'radio', options: ['small', 'medium', 'large'], description: 'Desktop width: 512, 704 or 960px.' },
    },
    args: {
        slots: { dialog: 'Orders are what fleet commanders and contract seeders need built.' },
    },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'Learn more' })
        await expect(button).toHaveClass('page-help')
        await expect(button).toHaveAttribute('title', 'Learn more')
        await expect(button.textContent?.trim()).toBe('?')
    },
}

export const CustomLabel = {
    args: { label: 'How SRP works' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'How SRP works' })).toBeVisible()
    },
}

export const LabelledTrigger = {
    args: { label: 'How orders work' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const button = within(canvasElement).getByRole('button', { name: 'How orders work' })
        await expect(button).toHaveAttribute('type', 'button')
        await expect(button.querySelector('[aria-hidden="true"]')?.textContent).toBe('?')
    },
}
