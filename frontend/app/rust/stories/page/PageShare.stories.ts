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
                    'It copies the page\'s address with the pilot\'s referral code (`?ref=`) and a toast says "Link copied"; on phones it opens the share sheet. Signed out, the address is plain. `src/helpers/share_pages.ts` says which pages have it.',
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
    },
}

export const Copied = {
    name: 'After a press',
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // What the page's Toast adds (helpers/toast.ts).
        const copied: string[][] = []
        ;(window as any).copy_text = async (...args: string[]) => { copied.push(args) }
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByRole('button', { name: 'Share this page' }))
        await waitFor(() => expect(copied.length).toBe(1))
        await expect(copied[0][1]).toBe('Link copied')
        await expect(copied[0][0]).not.toContain('ref=')
    },
}

export const OneThing = {
    name: 'A page about one thing',
    args: { path: '/ships/fittings/normal/12-ac-rifter/' },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Share this page' })).toBeVisible()
    },
}
