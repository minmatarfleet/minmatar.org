import { expect, fn, userEvent, waitFor, within } from 'storybook/test'
import PageFormButton from '@components/page/PageFormButton.astro'
import Button from '@components/blocks/Button.astro'

type Ctx = { canvasElement: HTMLElement }

const in_form = (Story: () => unknown) => `
<form id="story-form" x-data="{ link: '' }">
    <label for="story-link">Killmail link</label>
    <input id="story-link" name="link" x-model="link" />
    ${Story()}
</form>`

export default {
    title: 'Page/PageFormButton',
    component: PageFormButton,
    decorators: [in_form],
    parameters: {
        docs: {
            description: {
                component: [
                    'The button that sends a form (#4006). It goes after the last question, is red, and is full width on phones. Its words are the ones on the button that opened the form: Create, Add, Submit or Save.',
                    'While it is off the screen the page\'s bottom bar (`PageBar`) shows it, with one live `fact` if there is one, and pressing it there presses this one. Settings forms use `SaveBar` instead.',
                    'Cancel, or another quiet choice, goes in the default slot.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        label: { control: 'text', description: 'A verb naming the result.' },
        title: { control: 'text', description: 'What the bottom bar calls the form, usually the page\'s title.' },
        fact: { control: 'text', description: 'Alpine expression, in the form\'s scope, for one live fact in the bar.' },
        disabled_when: { control: 'text', description: 'Alpine expression that keeps the button off.' },
    },
    args: { label: 'Create report', title: 'Create battle report' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        // The browser would load the answer over the story.
        const sent = fn((event: Event) => event.preventDefault())
        canvasElement.querySelector('form')?.addEventListener('submit', sent)
        const button = within(canvasElement).getByRole('button', { name: 'Create report' })
        await expect(button).toHaveAttribute('type', 'submit')
        await userEvent.click(button)
        await expect(sent).toHaveBeenCalledTimes(1)
    },
}

export const Disabled = {
    name: 'Off until the form can be sent',
    args: { disabled_when: '!link' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const button = canvas.getByRole('button', { name: 'Create report' }) as HTMLButtonElement
        await waitFor(() => expect(button.disabled).toBe(true))
        await userEvent.type(canvas.getByLabelText('Killmail link'), 'zkillboard.com/kill/1/')
        await waitFor(() => expect(button.disabled).toBe(false))
    },
}

export const WithCancel = {
    name: 'With a quiet second choice',
    args: { slots: { default: { component: Button, props: { variant: 'ghost', size: 'sm', href: '/brs/' }, slots: { default: 'Cancel' } } } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('link', { name: 'Cancel' })).toHaveAttribute('href', '/brs/')
    },
}
