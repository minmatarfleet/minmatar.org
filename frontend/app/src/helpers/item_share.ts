/** The words of a shared link to one corporation, doctrine or campaign (docs/link-previews.md). */
import type { CampaignDetail, CorporationInfo } from '@dtypes/api.minmatar.org'
import type { DoctrineType } from '@dtypes/layout_components'
import type { TranslationKey } from '@helpers/i18n'
import { item_picture_path } from '@helpers/item_pictures'
import { first_sentence } from '@helpers/link_preview'
import { strip_markdown } from '@helpers/string'

type Translate = (key: TranslationKey) => string

export interface ItemShare {
    title:          string
    document_title: string
    description:    string
    /** The picture made for it, when there is one. */
    picture?:       string
}

const sentences = (...parts: string[]) => parts.filter(Boolean).join(' ')

type SharedCorporation = Pick<CorporationInfo, 'corporation_id' | 'corporation_name' | 'introduction' | 'biography'>

export async function corporation_share(corporation: SharedCorporation, t: Translate): Promise<ItemShare> {
    const name = corporation.corporation_name
    const about = corporation.introduction?.trim() || await strip_markdown(corporation.biography ?? '')
    return {
        title: name,
        document_title: t('corporations.detail.seo_title').replace('~NAME', () => name),
        description: sentences(first_sentence(about), t('link_preview.corporation.next')),
        picture: item_picture_path('corporations', corporation.corporation_id, name),
    }
}

export function doctrine_share(doctrine: Pick<DoctrineType, 'id' | 'name' | 'description'>, t: Translate): ItemShare {
    // "Kikimora Doctrine" is already called one.
    const name = doctrine.name.replace(/\s+doctrine$/i, '')
    return {
        title: t('link_preview.doctrine.title').replace('~NAME', () => name),
        document_title: t('link_preview.doctrine.google').replace('~NAME', () => name),
        description: sentences(first_sentence(doctrine.description), t('link_preview.doctrine.next')),
        picture: item_picture_path('doctrines', doctrine.id, doctrine.name),
    }
}

/** An undisclosed campaign is only an Upcoming Campaign to who isn't on it: nothing of it may be said. */
export const is_coming_soon = (campaign: Pick<CampaignDetail, 'redacted' | 'undisclosed'>) =>
    Boolean(campaign.redacted && campaign.undisclosed)

export async function campaign_share(campaign: Pick<CampaignDetail, 'slug' | 'name' | 'tagline' | 'description_md'>, t: Translate): Promise<ItemShare> {
    const about = (await strip_markdown(campaign.description_md ?? '')).trim() || campaign.tagline
    return {
        title: campaign.name,
        document_title: t('link_preview.campaign.google').replace('~NAME', () => campaign.name),
        description: sentences(first_sentence(about), t('link_preview.campaign.next')),
        picture: item_picture_path('campaigns', campaign.slug, campaign.name),
    }
}
