import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import PostActions from '@components/blocks/PostActions.astro'

// The post's actions are one Actions menu, top right on the card (#3226).
// Trash and Remove are destructive: they are danger items with a visible name.
async function render(state: string) {
    const container = await AstroContainer.create()
    return container.renderToString(PostActions, {
        props: { post: { post_id: 7, state, title: 'A post' } as never },
    })
}

function button_with(html: string, marker: string): string {
    const match = html.match(new RegExp(`<button[^>]*${marker}[^>]*>([\\s\\S]*?)</button>`))
    return match?.[0] ?? ''
}

test('the actions are one menu that the swap can replace', async () => {
    const html = await render('published')
    expect(html).toContain('id="post-actions-7"')
    expect(html).toContain('action-menu')
    expect(html).toContain('aria-label="Actions: A post"')
})

test('the Trash item is a named danger item that closes the menu', async () => {
    const html = await render('published')
    const trash = button_with(html, 'show_trash_post_confirm')
    expect(trash).toContain('action-menu-item--danger')
    expect(trash).toContain('close(); show_trash_post_confirm()')
    expect(trash).toContain('Trash post')
})

test('the Remove item on a trashed post is a named danger item', async () => {
    const html = await render('trash')
    const remove = button_with(html, 'show_remove_post_confirm')
    expect(remove).toContain('action-menu-item--danger')
    expect(remove).toContain('Remove post')
    expect(html).not.toContain('show_trash_post_confirm')
})

test('Edit comes first, and a trashed post cannot be edited', async () => {
    const published = await render('published')
    expect(published.indexOf('/posts/7')).toBeLessThan(published.indexOf('show_unpublish_post_confirm'))
    expect(await render('trash')).not.toContain('/posts/7')
})
