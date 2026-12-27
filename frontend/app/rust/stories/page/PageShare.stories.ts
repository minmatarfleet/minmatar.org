import { expect, userEvent, waitFor, within } from 'storybook/test'
import PageShare from '@components/page/PageShare.astro'

export default {
    title: 'Page/PageShare',
    component: PageShare,
    parameters: {
        docs: {
            description: {
                component: [
                    'The share icon on the end of a page\'s title (#3979). `PageTitle` draws it on every page people can share, so pages don\'t add it; a page with an `<h1>` of its own puts it beside that.',
                    'It copies the page\'s address with the pilot\'s referral code (`?ref=`) and says "Link copied"; on phones it opens the share sheet. Signed out, the address is plain. `src/helpers/share_pages.ts` says which pages have it.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        path: { control: 'text', description: 'The page it is on, in a partial or a story; the current page otherwise.' },
    },
    args: { path: '/brs/' },
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        const button = canvas.getByRole('button', { name: 'Share this page' })
        await expect(button).toBeVisible()
        await expect(canvas.getByRole('status')).toBeInTheDocument()
        await waitFor(() => expect(canvas.queryByText('Link copied')).not.toBeVisible())
    },
}

export const Copied = {
    name: 'After a press',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        let copied = ''
        Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (text: string) => { copied = text } } })
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Share this page' }))
        await waitFor(() => expect(canvas.getByText('Link copied')).toBeVisible())
        await expect(copied).not.toContain('ref=')
    },
}

export const OneThing = {
    name: 'A page about one thing',
    args: { path: '/ships/fittings/normal/12-ac-rifter/' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Share this page' })).toBeVisible()
    },
}
