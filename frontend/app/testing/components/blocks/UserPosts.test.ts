import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import type { PostListUI } from '@dtypes/layout_components'
import UserPosts from '@components/blocks/UserPosts.astro'

const post = (fields: Partial<PostListUI> = {}): PostListUI => ({
    post_id: 252,
    title: 'Frontlines issue 9',
    state: 'published',
    slug: 'frontlines-issue-9',
    date_posted: '2026-11-20T12:00:00Z',
    user_id: 7,
    author: { character_id: 2112954532, character_name: 'Author' },
    tags: ['Frontlines'],
    ...fields,
})

async function render(posts: PostListUI[], trash = false) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(UserPosts, { props: { posts, trash } })
    return new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')
}

const action = (doc: Document, label: string) =>
    [...doc.querySelectorAll('.button')].find((button) => button.textContent?.trim() === label) as HTMLElement

// /posts/ showed four identical red buttons per row (#3417).
test('Edit is the one solid action on a published post; Switch to draft, Trash and View are outlined', async () => {
    const doc = await render([post()])

    expect(action(doc, 'Edit').classList.contains('outline')).toBe(false)
    for (const label of ['Switch to draft', 'Trash', 'View'])
        expect(action(doc, label).classList.contains('outline')).toBe(true)
})

test('View opens the public post page, also for a post without a slug', async () => {
    const doc = await render([post(), post({ post_id: 253, title: 'No slug', slug: '' })])
    const views = [...doc.querySelectorAll('a.button')].filter((link) => link.textContent?.trim() === 'View')

    expect(views.map((link) => link.getAttribute('href'))).toEqual([
        '/alliance/propaganda/frontlines-issue-9-252',
        '/alliance/propaganda/253',
    ])
})

test('in the trash, Remove is outlined', async () => {
    const doc = await render([post({ state: 'trash' })], true)

    expect(action(doc, 'Remove').classList.contains('outline')).toBe(true)
})
