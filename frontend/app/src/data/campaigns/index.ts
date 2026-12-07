import { COVER_IMAGE as ETHERIUM_COVER, CAMPAIGN_ISK_DESTROYED as ETHERIUM_ISK } from '@/data/campaigns/etherium-reach'
import { COVER_IMAGE as PROVIDENCE_COVER, CAMPAIGN_ISK_DESTROYED as PROVIDENCE_ISK } from '@/data/campaigns/providence'
import { COVER_IMAGE as SCALDING_COVER, PERIOD_SCALDING_ISK_KILLS as SCALDING_ISK } from '@/data/campaigns/scalding-pass'
import { COVER_IMAGE as HEK_COVER, ISK_DESTROYED as HEK_ISK } from '@/data/campaigns/hek'
import { COVER_IMAGE as AUGA_COVER, CAMPAIGN_ISK_DESTROYED as AUGA_ISK, ALLIANCE_PATH as AUGA_PATH, SLUG as AUGA_SLUG } from '@/data/campaigns/auga'
import { formatIsk } from '@/data/campaigns/hek'
import { COVER_IMAGE as WARZONE_COVER, PERMALINK_PATH as WARZONE_PATH, YC128_07 } from '@/data/warzone/yc128-07'
import { PERMALINK_PATH as WARZONE_08_PATH, YC128_08 } from '@/data/warzone/yc128-08'
import { PERMALINK_PATH as WARZONE_09_PATH, YC128_09 } from '@/data/warzone/yc128-09'
import { PERMALINK_PATH as WARZONE_10_PATH, YC128_10 } from '@/data/warzone/yc128-10'
import { PERMALINK_PATH as WARZONE_11_PATH, YC128_11 } from '@/data/warzone/yc128-11'
import { PERMALINK_PATH as WARZONE_GC_10_PATH, GALLENTE_CALDARI_YC128_10 } from '@/data/warzone/gallente-caldari-yc128-10'
import { PERMALINK_PATH as WARZONE_GC_11_PATH, GALLENTE_CALDARI_YC128_11 } from '@/data/warzone/gallente-caldari-yc128-11'
import {
    COVER_IMAGE as AMAMAKE_COVER,
    PERMALINK_PATH as AMAMAKE_08_PATH,
    YC128_08 as AMAMAKE_YC128_08,
} from '@/data/amamake-market/yc128-08'
import {
    PERMALINK_PATH as AMAMAKE_09_PATH,
    YC128_09 as AMAMAKE_YC128_09,
} from '@/data/amamake-market/yc128-09'
import {
    PERMALINK_PATH as AMAMAKE_10_PATH,
    YC128_10 as AMAMAKE_YC128_10,
} from '@/data/amamake-market/yc128-10'
import {
    PERMALINK_PATH as AMAMAKE_11_PATH,
    YC128_11 as AMAMAKE_YC128_11,
} from '@/data/amamake-market/yc128-11'

export type CampaignKind = 'campaign' | 'siege' | 'warzone'
export type WarzoneReportType = 'frontline' | 'economic'

type CampaignMetaShared = {
    slug: string
    path: string
    nameKey: string
    periodKey: string
    excerptKey: string
    coverImage: string
    iskDestroyed: number
    sortOrder: number
    /** i18n key for the card's ISK figure label. Defaults to `destroyed`. */
    isk_label_key?: string
    /** Campaign/siege end date for content-stream sorting. */
    published_at: Date
    /** Reachable by its URL only: left out of the content strips and the sitemap. */
    hidden?: boolean
}

export type CampaignMeta =
    | (CampaignMetaShared & { kind: 'campaign' | 'siege' })
    | (CampaignMetaShared & { kind: 'warzone'; warzone_type: WarzoneReportType })

export const campaigns: CampaignMeta[] = [
    {
        slug: 'etherium-reach',
        path: '/alliance/campaigns/etherium-reach/',
        nameKey: 'campaigns.etherium_reach.name',
        periodKey: 'campaigns.etherium_reach.campaign_period',
        excerptKey: 'campaigns.etherium_reach.leading_text',
        coverImage: ETHERIUM_COVER,
        iskDestroyed: ETHERIUM_ISK,
        sortOrder: 1,
        kind: 'campaign',
        published_at: new Date('2026-06-18T00:00:00Z'),
    },
    {
        slug: 'providence',
        path: '/alliance/campaigns/providence/',
        nameKey: 'campaigns.providence.name',
        periodKey: 'campaigns.providence.campaign_period',
        excerptKey: 'campaigns.providence.leading_text',
        coverImage: PROVIDENCE_COVER,
        iskDestroyed: PROVIDENCE_ISK,
        sortOrder: 2,
        kind: 'campaign',
        published_at: new Date('2025-03-31T00:00:00Z'),
    },
    {
        slug: 'scalding-pass',
        path: '/alliance/campaigns/scalding-pass/',
        nameKey: 'campaigns.scalding_pass.name',
        periodKey: 'campaigns.scalding_pass.campaign_period',
        excerptKey: 'campaigns.scalding_pass.leading_text',
        coverImage: SCALDING_COVER,
        iskDestroyed: SCALDING_ISK,
        sortOrder: 3,
        kind: 'campaign',
        published_at: new Date('2024-05-31T00:00:00Z'),
    },
    {
        slug: 'hek',
        path: '/alliance/campaigns/hek/',
        nameKey: 'campaigns.hek.name',
        periodKey: 'campaigns.hek.campaign_period',
        excerptKey: 'campaigns.hek.leading_text',
        coverImage: HEK_COVER,
        iskDestroyed: HEK_ISK,
        sortOrder: 4,
        kind: 'campaign',
        published_at: new Date('2023-11-30T00:00:00Z'),
    },
    {
        slug: AUGA_SLUG,
        path: AUGA_PATH,
        nameKey: 'campaigns.auga.name',
        periodKey: 'campaigns.auga.campaign_period',
        excerptKey: 'campaigns.auga.leading_text',
        coverImage: AUGA_COVER,
        iskDestroyed: AUGA_ISK,
        sortOrder: 1,
        kind: 'siege',
        published_at: new Date('2026-07-18T00:00:00Z'),
    },
    {
        slug: 'yc128-07',
        path: WARZONE_PATH,
        nameKey: 'warzone.yc128_07.name',
        periodKey: 'warzone.yc128_07.period',
        excerptKey: 'warzone.yc128_07.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: YC128_07.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        published_at: new Date('2026-07-31T00:00:00Z'),
    },
    {
        slug: 'yc128-08',
        path: WARZONE_08_PATH,
        nameKey: 'warzone.yc128_08.name',
        periodKey: 'warzone.yc128_08.period',
        excerptKey: 'warzone.yc128_08.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: YC128_08.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        published_at: new Date('2026-08-31T00:00:00Z'),
    },
    {
        slug: 'yc128-09',
        path: WARZONE_09_PATH,
        nameKey: 'warzone.yc128_09.name',
        periodKey: 'warzone.yc128_09.period',
        excerptKey: 'warzone.yc128_09.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: YC128_09.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        published_at: new Date('2026-09-30T00:00:00Z'),
    },
    {
        slug: 'yc128-10',
        path: WARZONE_10_PATH,
        nameKey: 'warzone.yc128_10.name',
        periodKey: 'warzone.yc128_10.period',
        excerptKey: 'warzone.yc128_10.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: YC128_10.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        published_at: new Date('2026-10-31T00:00:00Z'),
    },
    {
        slug: 'yc128-11',
        path: WARZONE_11_PATH,
        nameKey: 'warzone.yc128_11.name',
        periodKey: 'warzone.yc128_11.period',
        excerptKey: 'warzone.yc128_11.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: YC128_11.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        published_at: new Date('2026-11-30T00:00:00Z'),
    },
    {
        slug: 'gallente-caldari-yc128-11',
        path: WARZONE_GC_11_PATH,
        nameKey: 'warzone.gallente_caldari_yc128_11.name',
        periodKey: 'warzone.gallente_caldari_yc128_11.period',
        excerptKey: 'warzone.gallente_caldari_yc128_11.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: GALLENTE_CALDARI_YC128_11.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        hidden: true,
        published_at: new Date('2026-11-30T00:00:00Z'),
    },
    {
        slug: 'gallente-caldari-yc128-10',
        path: WARZONE_GC_10_PATH,
        nameKey: 'warzone.gallente_caldari_yc128_10.name',
        periodKey: 'warzone.gallente_caldari_yc128_10.period',
        excerptKey: 'warzone.gallente_caldari_yc128_10.leading_text',
        coverImage: WARZONE_COVER,
        iskDestroyed: GALLENTE_CALDARI_YC128_10.sampled_isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'frontline',
        hidden: true,
        published_at: new Date('2026-10-31T00:00:00Z'),
    },
    {
        slug: 'amamake-market-yc128-08',
        path: AMAMAKE_08_PATH,
        nameKey: 'amamake_market.yc128_08.name',
        periodKey: 'amamake_market.yc128_08.period',
        excerptKey: 'amamake_market.yc128_08.leading_text',
        coverImage: AMAMAKE_COVER,
        iskDestroyed: AMAMAKE_YC128_08.sales.isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'economic',
        isk_label_key: 'sold',
        published_at: AMAMAKE_YC128_08.published_at,
    },
    {
        slug: 'amamake-market-yc128-09',
        path: AMAMAKE_09_PATH,
        nameKey: 'amamake_market.yc128_09.name',
        periodKey: 'amamake_market.yc128_09.period',
        excerptKey: 'amamake_market.yc128_09.leading_text',
        coverImage: AMAMAKE_COVER,
        iskDestroyed: AMAMAKE_YC128_09.sales.isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'economic',
        isk_label_key: 'sold',
        published_at: AMAMAKE_YC128_09.published_at,
    },
    {
        slug: 'amamake-market-yc128-10',
        path: AMAMAKE_10_PATH,
        nameKey: 'amamake_market.yc128_10.name',
        periodKey: 'amamake_market.yc128_10.period',
        excerptKey: 'amamake_market.yc128_10.leading_text',
        coverImage: AMAMAKE_COVER,
        iskDestroyed: AMAMAKE_YC128_10.sales.isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'economic',
        isk_label_key: 'sold',
        published_at: AMAMAKE_YC128_10.published_at,
    },
    {
        slug: 'amamake-market-yc128-11',
        path: AMAMAKE_11_PATH,
        nameKey: 'amamake_market.yc128_11.name',
        periodKey: 'amamake_market.yc128_11.period',
        excerptKey: 'amamake_market.yc128_11.leading_text',
        coverImage: AMAMAKE_COVER,
        iskDestroyed: AMAMAKE_YC128_11.sales.isk,
        sortOrder: 0,
        kind: 'warzone',
        warzone_type: 'economic',
        isk_label_key: 'sold',
        published_at: AMAMAKE_YC128_11.published_at,
    },
]

export function getCampaigns(): CampaignMeta[] {
    return campaigns
        .filter((c) => c.kind === 'campaign')
        .sort((a, b) => a.sortOrder - b.sortOrder)
}

export function getSieges(): CampaignMeta[] {
    return campaigns
        .filter((c) => c.kind === 'siege')
        .sort((a, b) => a.sortOrder - b.sortOrder)
}

/** Campaigns and sieges; monthly warzone reports have their own strip. */
export function getAllCampaigns(): CampaignMeta[] {
    return campaigns
        .filter((c) => c.kind !== 'warzone')
        .sort((a, b) => b.published_at.getTime() - a.published_at.getTime())
}

const WARZONE_TYPE_ORDER: Record<WarzoneReportType, number> = {
    frontline: 0,
    economic: 1,
}

function is_warzone_report(
    campaign: CampaignMeta,
): campaign is CampaignMeta & { kind: 'warzone'; warzone_type: WarzoneReportType } {
    return campaign.kind === 'warzone'
}

/** Listed Frontline and Economic reports (hidden ones, like Gallente–Caldari, are reached from the report's switch), newest month first; Frontline before Economic in the same month. */
export function getWarzoneReports(): CampaignMeta[] {
    return campaigns
        .filter(is_warzone_report)
        .filter((c) => !c.hidden)
        .sort((a, b) => {
            const by_date = b.published_at.getTime() - a.published_at.getTime()
            if (by_date !== 0) return by_date
            return WARZONE_TYPE_ORDER[a.warzone_type] - WARZONE_TYPE_ORDER[b.warzone_type]
        })
}

export { formatIsk }
