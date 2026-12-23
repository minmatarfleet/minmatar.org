import { describe, expect, it } from 'vitest'
import { experimental_AstroContainer as AstroContainer } from 'astro/container'

import DiscordEmbedPreview from '@components/blocks/DiscordEmbedPreview.astro'

describe('DiscordEmbedPreview', () => {
    it('marks only link buttons as opening a page', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(DiscordEmbedPreview, {
            props: {
                kind: 'fleet_ping',
                payload: {
                    embeds: [{ title: 'Ping' }],
                    components: [{
                        components: [
                            { label: 'Press me' },
                            { label: 'View Fleet Information', url: 'https://my.minmatar.org/fleets/history/7' },
                        ],
                    }],
                },
            },
        })
        expect(html).toMatch(/>Press me<\/span>/)
        expect(html).toMatch(/>View Fleet Information ↗<\/span>/)
    })
})
