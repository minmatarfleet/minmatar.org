// @vitest-environment node
// Values put into an Alpine expression are JSON, so a quote in one can't end the string and run as code.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it, vi } from 'vitest'

const map = vi.hoisted(() => ({
    get_system_id: vi.fn(),
    find_system_planets: vi.fn(),
    find_systems_moons: vi.fn(),
}))
vi.mock('@helpers/sde/map', () => map)

import PageCover from '@components/page/partials/PageCover.astro'
import PlanetOptions from '@/pages/partials/planets_select_options.astro'

const HOSTILE = `x'); globalThis.ran = true; ('"</div>`

const decode = (html: string) => html
    .replace(/&#39;/g, "'").replace(/&#34;|&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')

const x_init = (html: string, holds: string) => {
    const found = [...html.matchAll(/x-init="([^"]*)"/g)].map((match) => decode(match[1])).find((code) => code.includes(holds))
    if (!found) throw new Error(`no x-init with ${holds}`)
    return found
}

describe('values in Alpine expressions', () => {
    it('keeps a cover image with quotes as one string', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(PageCover, { props: { image: HOSTILE, image_990: '/a.jpg' } })
        const setItem = vi.fn()

        new Function('sessionStorage', x_init(html, 'current_bg'))({ setItem })

        expect(setItem).toHaveBeenCalledWith('current_bg', HOSTILE)
        expect(globalThis).not.toHaveProperty('ran')
    })

    it('stores an ordinary cover image unchanged', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(PageCover, { props: { image: '/images/cover.jpg', image_990: '/a.jpg' } })
        const setItem = vi.fn()

        new Function('sessionStorage', x_init(html, 'current_bg'))({ setItem })

        expect(setItem).toHaveBeenCalledWith('current_bg', '/images/cover.jpg')
    })

    it('keeps a planet lookup error with quotes as one string', async () => {
        map.get_system_id.mockRejectedValue(new Error(HOSTILE))
        const container = await AstroContainer.create()
        const html = await container.renderToString(PlanetOptions, {
            request: new Request('http://localhost:4321/partials/planets_select_options/?system=Amamake&fetch=planet'),
        })
        const remove = vi.fn()

        const error = new Function('$el', `let invalid_planet, invalid_planet_error; ${x_init(html, 'invalid_planet')}; return invalid_planet_error`)({ remove })

        expect(error).toBe(HOSTILE)
        expect(remove).toHaveBeenCalled()
        expect(globalThis).not.toHaveProperty('ran')
    })
})
