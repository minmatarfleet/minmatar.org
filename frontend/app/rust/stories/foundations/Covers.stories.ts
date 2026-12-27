import { expect } from 'storybook/test'
import CoverRule from '../../components/foundations/CoverRule.astro'
import { COVER_EXAMPLES, COVER_SKIES } from '../../foundations/cover_rule'

type Ctx = { canvasElement: HTMLElement }

const parts = (canvas: HTMLElement) => [...canvas.querySelectorAll<HTMLElement>('[data-part]')].map((el) => el.dataset.part)

export default {
    title: 'Foundations/Covers',
    component: CoverRule,
    parameters: {
        docs: {
            description: {
                component: [
                    'One of three skies, one clear subject on the right, dark on the left for the title. The page shades a cover only behind the name.',
                    'Draw a cover at 1600 by 800 with a tile of 800 by 400. A guide\'s go in `public/images/guides/covers` and `tiles`, named after its slug. `testing/conventions/covers.test.ts` measures every cover; the limits are in `rust/foundations/cover_rule.ts`. Every file is on **Imagery**.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        part: { control: 'inline-radio', options: ['all', 'skies', 'examples', 'check'], description: 'Show one part of the rule.' },
    },
    args: { part: 'all' },
}

export const Rule = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(parts(canvasElement)).toEqual(['skies', 'examples', 'check'])
    },
}

export const Skies = {
    name: 'Three skies',
    args: { part: 'skies' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(parts(canvasElement)).toEqual(['skies'])
        const skies = [...canvasElement.querySelectorAll<HTMLElement>('[data-sky]')]
        await expect(skies.map((el) => el.dataset.sky)).toEqual(COVER_SKIES.map(({ name }) => name))
        for (const sky of skies) await expect(sky.querySelectorAll('.covers img').length).toBe(3)
    },
}

export const DoAndDont = {
    name: 'Do and don\'t',
    args: { part: 'examples' },
    play: async ({ canvasElement }: Ctx) => {
        const examples = canvasElement.querySelectorAll('[data-example]')
        await expect(examples.length).toBe(COVER_EXAMPLES.length)
        for (const example of examples)
            await expect([...example.querySelectorAll('figcaption')].map((el) => el.textContent)).toEqual(['Don\'t', 'Do'])
    },
}

export const Limits = {
    args: { part: 'check' },
    play: async ({ canvasElement }: Ctx) => {
        const limits = [...canvasElement.querySelectorAll('tbody tr')].map((row) => row.querySelector('td')!.textContent)
        await expect(limits).toEqual(['30%', '48%', '3%', ''])
    },
}
