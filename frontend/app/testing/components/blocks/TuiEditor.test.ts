import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import TuiEditor from '@components/blocks/TuiEditor.astro'

async function render(content: string) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(TuiEditor, { props: { content } })
    return new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html')
}

const stored = (doc: Document) => JSON.parse(doc.querySelector('script#editor-content')?.textContent ?? 'null')

// Whoever opens a post's editor (its author, or an admin) must not run the
// HTML in it (TRB-11): the post waits as inert JSON for the editor.
test("the post's HTML is inert until the editor reads it", async () => {
    const doc = await render('Body <img src=y onerror="alert(1)">')

    expect(doc.querySelectorAll('body [onerror]')).toHaveLength(0)
    expect(doc.querySelectorAll('body img')).toHaveLength(0)
    expect(stored(doc)).toBe('Body <img src=y onerror="alert(1)">')
    expect(doc.querySelector('#editor')?.innerHTML).toBe('')
})

// The editor showed "&amp;" in Reddit image links: reading the post back
// from parsed HTML escaped "&" and "<" (#3417).
test('the editor gets the markdown exactly as written', async () => {
    const markdown = '![image](https://preview.redd.it/a.png?width=640&format=png)\n\n1 < 2 & <lite-youtube videoid="x"></lite-youtube>'
    const doc = await render(markdown)

    expect(stored(doc)).toBe(markdown)
})

test('a "</script>" in a post cannot end the script early', async () => {
    const doc = await render('before </script><img src=y onerror="alert(1)"> after')

    expect(doc.querySelectorAll('body [onerror]')).toHaveLength(0)
    expect(stored(doc)).toBe('before </script><img src=y onerror="alert(1)"> after')
})
