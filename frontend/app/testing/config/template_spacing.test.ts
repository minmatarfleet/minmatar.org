// A space between two inline items is a few pixels: enough to push a tab into its "More" menu.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import SectionTabs from '@components/blocks/SectionTabs.astro'
import config from '../../astro.config.mjs'
import { astro_5_spacing } from '../../template_spacing.mjs'

/** A compiled component with this template. */
const compiled = (template: string, { style = false } = {}) => [
    'import { createComponent as $$createComponent } from "astro/runtime"',
    ...(style ? ['import "/x.astro?astro&type=style&index=0&lang.css"'] : []),
    `const $$x = $$createComponent(($$result, $$props, $$slots) => {\n\treturn $$render\`${template}\`;\n}, "/x.astro", undefined);`,
    'export default $$x;',
].join('\n')
const spaced = (template: string, options = {}, id?: string) =>
    /\$\$render`([\s\S]*)`;\n\}, "/.exec(astro_5_spacing(compiled(template, options), id))![1]

const ROW = '<i> <b>${a}</b> <u>${b}</u> </i>'
const TIGHT = '<i><b>${a}</b><u>${b}</u></i>'

test('a component that starts with an expression has no space between its tags', () => {
    expect(spaced(`\${open && $$render\`${ROW}\`} \${rows.map((row) => $$render\`${ROW}\`)}`))
        .toBe(`\${open && $$render\`${TIGHT}\`}\${rows.map((row) => $$render\`${TIGHT}\`)}`)
})

test('one that starts with an element or a component keeps them', () => {
    for (const template of [`<div> \${open && $$render\`${ROW}\`} </div>`, `\${$$renderComponent($$result, "Card", Card, {}, { "default": ($$result) => $$render\`${ROW}\` })} \${open && $$render\`${ROW}\`}`])
        expect(spaced(template)).toBe(template)
})

test('text, preformatted text and attributes are left alone', () => {
    const template = '${open && $$render`<p title="a > b  c">Hello <b>you</b>, ${name} and <pre> <b>x</b> </pre>&nbsp;</p>`}'
    expect(spaced(template)).toBe(template)
})

test('a fragment has no space around its first expressions', () => {
    const fragment = (children: string) => `<p>\${$$renderComponent($$result, "Fragment", Fragment, {}, { "default": ($$result) => $$render\`${children}\` })}</p>`
    expect(spaced(fragment(' ${a} <b></b> <i></i> '))).toBe(fragment('${a}<b></b> <i></i> '))
})

test('the space before a <style> stays, so two components side by side keep their gap', () => {
    expect(spaced('<b></b>', { style: true })).toBe('<b></b> ')
    expect(spaced('${open && $$render`<b></b>`}', { style: true })).toBe('${open && $$render`<b></b>`}')
})

test('components listed as exceptions keep or lose all of it', () => {
    const template = `\${open && $$render\`${ROW}\`}`
    expect(spaced(template, {}, '/app/src/components/blocks/HtmxPager.astro')).toBe(template)
    expect(spaced(`<div>\${open && $$render\`${ROW}\`}</div>`, {}, '/app/src/pages/fleets/upcoming.astro')).toBe(`<div>\${open && $$render\`${TIGHT}\`}</div>`)
})

test('the site uses it: a tab and its count have no space between them', async () => {
    expect((config.vite!.plugins as any[]).flat().some((plugin) => plugin?.name === 'fl33t:template-spacing')).toBe(true)
    const container = await AstroContainer.create()
    const html = await container.renderToString(SectionTabs, {
        props: { tabs: [{ id: 'a', label: 'History', meta: '2' }], aria_label: 'Tabs', id_prefix: 'x' },
    })
    expect(html).toMatch(/role="tab"[^>]*>History<span/)
})
