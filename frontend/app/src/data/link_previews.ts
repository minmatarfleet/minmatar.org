import type { TranslationKey } from '@helpers/i18n'

/**
 * What a shared link to each of our pages shows (docs/link-previews.md). The
 * words are `link_preview.<key>.*` in ui.ts: `name` and `line` are drawn on the
 * picture; `title` and `description` go under the link in Discord and Reddit,
 * and `google` is the title in search results. A page without a `title` or
 * `description` here keeps its own.
 *
 * The picture is public/images/link-previews/<key>.jpg. After a change here,
 * run `node scripts/link_preview_pictures.mjs`.
 */
export interface LinkPreview {
    path:       string
    key:        LinkPreviewKey
    /** Under public/images. */
    art:        string
    /** How much of the picture's 1200 the art takes, from the right. Defaults to 960. */
    art_width?: number
    /** Also the picture of every page under it, over the page's own. For reports with an issue a month. */
    issues?:    boolean
}

export type LinkPreviewKey = TranslationKey extends infer K ? K extends `link_preview.${infer Key}.name` ? Key : never : never

export const LINK_PREVIEWS: readonly LinkPreview[] = [
    { path: '/', key: 'home', art: 'srp-cover.jpg' },

    { path: '/alliance/', key: 'alliance', art: 'hek-campaign.webp' },
    { path: '/alliance/content/', key: 'content', art: 'propaganda-cover.jpg' },
    { path: '/alliance/corporations/', key: 'corporations', art: 'ceos.webp', art_width: 760 },
    { path: '/alliance/corporations/associates/', key: 'associates', art: 'capitals-tribe-cover.webp' },
    { path: '/alliance/corporations/quiz/', key: 'quiz', art: 'corporations/quiz/discord.jpg', art_width: 760 },
    { path: '/alliance/story/', key: 'story', art: 'etherium-campaign.webp' },
    { path: '/alliance/tribes/', key: 'tribes', art: 'groups-cover.jpg' },
    { path: '/alliance/values/', key: 'values', art: 'advocate-cover.jpg' },
    { path: '/brand/', key: 'brand', art: 'thinkspeak-cover.jpg' },
    { path: '/mcp/', key: 'mcp', art: 'fleets-cover.jpg' },

    { path: '/campaigns/', key: 'campaigns', art: 'providence-campaign.webp' },

    { path: '/learning/', key: 'learning', art: 'guides-cover.jpg' },
    { path: '/learning/guides/', key: 'guides', art: 'guides-cover.jpg' },
    { path: '/guides/', key: 'guides', art: 'guides-cover.jpg' },
    { path: '/learning/guides/navy-destroyer-metagame/', key: 'destroyers', art: 'corporations/l34rn/talwar.png' },
    { path: '/learning/mentors/', key: 'mentors', art: 'guides-cover.jpg' },

    { path: '/ships/', key: 'ships', art: 'readiness-cover.jpg' },
    { path: '/ships/fittings/', key: 'fittings', art: 'fits-cover.jpg' },
    { path: '/ships/doctrines/', key: 'doctrines', art: 'doctrines-cover.jpg' },

    { path: '/fleets/', key: 'fleet', art: 'fleets-cover.jpg' },
    { path: '/voice/', key: 'voice', art: 'comunity-tribe-cover.webp' },

    { path: '/market/', key: 'market', art: 'market-cover.jpg' },
    { path: '/market/buyback/', key: 'buyback', art: 'buyback-cover.jpg' },
    { path: '/market/fitting_orders/', key: 'fitted_ships', art: 'market-cover.jpg' },
    { path: '/market/freight/calculator/', key: 'freight', art: 'freight-service-cover.jpg' },

    { path: '/industry/', key: 'industry', art: 'industry-tribe-cover.webp' },
    { path: '/industry/blueprints/', key: 'blueprints', art: 'blueprint-cover.jpg' },
    { path: '/industry/loyalty/', key: 'loyalty', art: 'loyalty-points-cover.webp' },
    { path: '/industry/orders/', key: 'industry_orders', art: 'industry-cover.jpg' },

    { path: '/universe/', key: 'universe', art: 'home-auga-cover.jpg' },
    { path: '/universe/locations/', key: 'universe', art: 'home-auga-cover.jpg' },
    { path: '/intel/combatlog/', key: 'combat_log', art: 'combatlog-cover.jpg' },
    { path: '/amamake-market/', key: 'amamake', art: 'home-amamake-cover-eve.jpg', issues: true },
    { path: '/warzone/', key: 'warzone', art: 'warzone-cover.jpg', issues: true },
]
