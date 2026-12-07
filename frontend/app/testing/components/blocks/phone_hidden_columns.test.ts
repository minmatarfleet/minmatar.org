import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import CampaignPayoutCodeRow from '@components/blocks/CampaignPayoutCodeRow.astro'
import PostTagsManager from '@components/blocks/PostTagsManager.astro'

// Phones hide a manage table's wide columns; what they carry still reads under the row's name (#3416).

test('a payout code shows what it counts as under the code, for phones', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(CampaignPayoutCodeRow, {
        props: {
            row: { event_code: 359, site_kind: 'small', label: 'Small complex', confirmed: true, seen: 4 },
            colspan: 5,
            counts_as: 'Small complex',
            row_url: '/partials/campaign_payout_codes_component/?part=row&code=359',
            switch_url: '/partials/campaign_payout_codes_component/?part=switch&code=359',
        },
    })
    expect(html).toMatch(/<span class="[^"]*manage-who__sub[^"]*market-phone-only[^"]*"[^>]*>Small complex<\/span>/)
})

test('an unmapped payout code keeps its "Not mapped" note and no phone line', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(CampaignPayoutCodeRow, {
        props: {
            row: { event_code: 999, site_kind: null, label: '', confirmed: false, seen: 1 },
            colspan: 5,
            counts_as: 'Not mapped',
            row_url: '/x',
            switch_url: '/y',
        },
    })
    expect(html).not.toContain('market-phone-only')
})

test('a post tag says Rename under its name, for phones that hide the button', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(PostTagsManager, {
        props: { tags: [{ tag_id: 1, tag: 'Fleet', post_count: 3 }, { tag_id: 2, tag: 'Market', post_count: 1 }] },
    })
    expect(html).toMatch(/<span class="[^"]*manage-who__sub[^"]*market-phone-only[^"]*"[^>]*>Rename<\/span>/)
})
