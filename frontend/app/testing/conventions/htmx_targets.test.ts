// htmx sends nothing when the element a button names isn't on the page, and
// says so only in the console. ESI health's "Message pilots" lost its result
// box that way when the page moved into Admin (#3844).
import { expect, test } from 'vitest'
import { source_files } from './scan'

/** Ids put together from parts, which a search of the text can't find. */
const BUILT = new Set(['modal-description'])

test('every id a target names is on some page', () => {
    const files = source_files()
    const texts = files.map(({ text }) => text).join('\n')
    const missing = files.flatMap(({ path, text }) =>
        [...text.matchAll(/\b(?:hx-)?target=(["'])#([a-z][\w-]*)\1/g)]
            .map(([, , id]) => id)
            .filter((id) => !BUILT.has(id) && !new RegExp(`(["'\`])${id}\\1`).test(texts))
            .map((id) => `${path}: #${id}`)
    )
    expect(missing).toEqual([])
})
