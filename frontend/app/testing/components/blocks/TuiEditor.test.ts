import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import TuiEditor from '@components/blocks/TuiEditor.astro'

// Whoever opens a post's editor (its author, or an admin) must not run the
// HTML in it (TRB-11): the post waits in an inert <template> for the editor.
test("the post's HTML is inert until the editor reads it", async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(TuiEditor, {
        props: { content: 'Body <img src=y onerror="alert(1)">' },
    })
    const doc = new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')

    expect(doc.querySelectorAll('body [onerror]')).toHaveLength(0)
    const template = doc.querySelector('template#editor-content') as HTMLTemplateElement
    expect(template.innerHTML).toContain('onerror')
    expect(doc.querySelector('#editor')?.innerHTML).toBe('')
})
