import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import PostActions from '@components/blocks/PostActions.astro'

// Trash and Remove are destructive: they read as secondary (outlined) buttons and,
// being icon-only, carry an accessible name (#3416).
async function render(state: string) {
    const container = await AstroContainer.create()
    return container.renderToString(PostActions, {
        props: { post: { post_id: 7, state } as never },
    })
}

function button_with(html: string, marker: string): string {
    return html.match(new RegExp(`<button[^>]*${marker}[^>]*>`))?.[0] ?? ''
}

test('the Trash button is outlined and named', async () => {
    const html = await render('published')
    const trash = button_with(html, 'show_trash_post_confirm')
    expect(trash).toMatch(/class="[^"]*\boutline\b/)
    expect(trash).toContain('aria-label="Trash post"')
})

test('the Remove button on a trashed post is outlined and named', async () => {
    const html = await render('trash')
    const remove = button_with(html, 'show_remove_post_confirm')
    expect(remove).toMatch(/class="[^"]*\boutline\b/)
    expect(remove).toContain('aria-label="Remove post"')
})
