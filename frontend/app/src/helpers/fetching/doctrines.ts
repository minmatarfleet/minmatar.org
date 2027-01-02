import { useTranslations } from '@i18n/utils';

const t = useTranslations('en');

import type { DoctrineType, DoctrineTypes } from '@dtypes/layout_components'
import { doctrine_types } from '@dtypes/layout_components'
import type { Doctrine, PlacedFitting } from '@dtypes/api.minmatar.org'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import { get_doctrines, get_doctrine_by_id } from '@helpers/api.minmatar.org/doctrines'
import { doctrine_cover } from '@helpers/doctrine_cover'
import { get_fitting_item } from '@helpers/fetching/ships'

function normalize_doctrine_type(type: string): DoctrineTypes {
    if (type === 'training') {
        return 'non_strategic'
    }
    if (doctrine_types.includes(type as DoctrineTypes)) {
        return type as DoctrineTypes
    }
    return 'non_strategic'
}

/** A doctrine's list of fits, each with what it does there. */
const placed_items = (fittings: PlacedFitting[] | undefined) =>
    Promise.all((fittings ?? []).map(async (fitting) => ({
        ...await get_fitting_item(fitting),
        doctrine_role: fitting.doctrine_role ?? null,
        capital_class: fitting.capital_class ?? null,
        capital_order: fitting.capital_order ?? null,
        variants: fitting.variants ?? [],
    })))

const variant_fields = ({ navy_variant = false, default_variant = null, staging_variants = [] }: Doctrine) =>
    ({ navy_variant, default_variant, staging_variants })

const doctrine_option = (doctrine: Doctrine): DoctrineType => ({
    id: doctrine.id,
    name: doctrine.name,
    description: doctrine.description,
    created_at: doctrine.created_at,
    updated_at: doctrine.updated_at,
    type: normalize_doctrine_type(doctrine.type),
    primary_fittings: [],
    secondary_fittings: [],
    support_fittings: [],
    utility_fittings: [],
    alts_fittings: [],
    capitals_fittings: [],
    location_ids: doctrine.location_ids ?? [],
    ...variant_fields(doctrine),
})

/** For the fleet form: no fittings, no SDE. With a token, the default variant of stagings only this pilot may see too. */
export async function fetch_doctrine_options(token?: ApiToken): Promise<DoctrineType[]> {
    return (await get_doctrines(token)).map(doctrine_option)
}

/** Every doctrine with only the ship its card shows, for moving between doctrines. */
export async function fetch_doctrine_covers(): Promise<DoctrineType[]> {
    return await Promise.all((await get_doctrines()).map(async (doctrine) => {
        const cover = doctrine_cover(doctrine)
        return { ...doctrine_option(doctrine), primary_fittings: await placed_items(cover && [cover]) }
    }))
}

export async function fetch_doctrines(token?: ApiToken) {
    const api_doctrines:Doctrine[] = await get_doctrines(token)

    return await Promise.all(api_doctrines.map(async (doctrine) => {
        return {            
            id: doctrine.id,
            name: doctrine.name,
            description: doctrine.description,
            created_at: doctrine.created_at,
            updated_at: doctrine.updated_at,
            type: normalize_doctrine_type(doctrine.type),
            primary_fittings: await placed_items(doctrine.primary_fittings),
            secondary_fittings: await placed_items(doctrine.secondary_fittings),
            support_fittings: await placed_items(doctrine.support_fittings),
            utility_fittings: await placed_items(doctrine.utility_fittings),
            alts_fittings: await placed_items(doctrine.alts_fittings),
            capitals_fittings: await placed_items(doctrine.capitals_fittings),
            location_ids: doctrine.location_ids ?? []
        } as DoctrineType
    }))
}

export async function fetch_doctrine_by_id(id:number) {
    let doctrine:Doctrine

    doctrine = await get_doctrine_by_id(id)

    return {            
        id: doctrine.id,
        name: doctrine.name,
        description: doctrine.description,
        created_at: doctrine.created_at,
        updated_at: doctrine.updated_at,
        type: normalize_doctrine_type(doctrine.type),
        primary_fittings: await placed_items(doctrine.primary_fittings),
        secondary_fittings: await placed_items(doctrine.secondary_fittings),
        support_fittings: await placed_items(doctrine.support_fittings),
        utility_fittings: await placed_items(doctrine.utility_fittings),
        alts_fittings: await placed_items(doctrine.alts_fittings),
        capitals_fittings: await placed_items(doctrine.capitals_fittings),
        location_ids: doctrine.location_ids ?? [],
        ...variant_fields(doctrine),
        retired: doctrine.retired ?? false,
    } as DoctrineType
}