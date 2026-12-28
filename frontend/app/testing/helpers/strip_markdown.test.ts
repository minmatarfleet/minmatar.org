// Page descriptions (search results, link previews) are the first paragraph of
// a Markdown text, as plain text.
import { describe, expect, test } from 'vitest'

import { strip_markdown } from '@helpers/string'

describe('strip_markdown', () => {
    test('takes the first paragraph, past a heading, without its formatting', async () => {
        const text = '# Title\n\nFly **safe** with [us](https://example.com/).\n\nSecond paragraph.'
        expect(await strip_markdown(text)).toBe('Fly safe with us.')
    })

    test('hands back plain characters, not HTML entities', async () => {
        expect(await strip_markdown(`Tom & Jerry's "5 < 6"`)).toBe(`Tom & Jerry's "5 < 6"`)
    })

    test('reads the paragraph inside a quote that comes first', async () => {
        expect(await strip_markdown('> Quoted\n\nAfter')).toBe('Quoted')
    })

    test('is empty when there is no paragraph', async () => {
        expect(await strip_markdown('')).toBe('')
        expect(await strip_markdown('# Only a title')).toBe('')
    })
})
