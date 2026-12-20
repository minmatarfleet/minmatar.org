import { useTranslations } from '@i18n/utils';

const t = useTranslations('en');

import type { DoctrineType, DoctrineTypes } from '@dtypes/layout_components'
import { doctrine_types } from '@dtypes/layout_components'
import type { Doctrine, Location } from '@dtypes/api.minmatar.org'
import { get_doctrines, get_doctrine_by_id } from '@helpers/api.minmatar.org/doctrines'
import { get_fitting_item } from '@helpers/fetching/ships'
import { get_locations_by_ids } from '@helpers/api.minmatar.org/locations'
import type { ApiToken } from '@helpers/api.minmatar.org/client'

function normalize_doctrine_type(type: string): DoctrineTypes {
    if (type === 'training') {
        return 'non_strategic'
    }
    if (doctrine_types.includes(type as DoctrineTypes)) {
        return type as DoctrineTypes
    }
    return 'non_strategic'
}

/** Id/name only — fleet schedule form dropdown. Does not hydrate fittings or SDE. */
export async function fetch_doctrine_options(): Promise<DoctrineType[]> {
    const api_doctrines: Doctrine[] = await get_doctrines()

    return api_doctrines.map((doctrine) => ({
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
    }))
}

/** `auth_token`: the locations are the ones this viewer may see (alliance stagings for members). */
export async function fetch_doctrines(auth_token?:ApiToken) {
    let api_doctrines:Doctrine[]

    api_doctrines = await get_doctrines()

    // Collect all unique location_ids from all doctrines
    const all_location_ids: number[] = []
    api_doctrines.forEach(doctrine => {
        if (doctrine.location_ids && doctrine.location_ids.length > 0) {
            doctrine.location_ids.forEach(location_id => {
                if (!all_location_ids.includes(location_id)) {
                    all_location_ids.push(location_id)
                }
            })
        }
    })

    // Fetch all locations at once
    let locations_map: Map<number, Location> = new Map()
    if (all_location_ids.length > 0) {
        try {
            const locations = await get_locations_by_ids(all_location_ids, auth_token)
            locations.forEach(location => {
                locations_map.set(location.location_id, location)
            })
        } catch (error) {
            console.error('Error fetching locations:', error)
        }
    }

    return await Promise.all(api_doctrines.map(async (doctrine) => {
        return {            
            id: doctrine.id,
            name: doctrine.name,
            description: doctrine.description,
            created_at: doctrine.created_at,
            updated_at: doctrine.updated_at,
            type: normalize_doctrine_type(doctrine.type),
            primary_fittings: await Promise.all(doctrine.primary_fittings.map(async (fitting) => await get_fitting_item(fitting) )),
            secondary_fittings: await Promise.all(doctrine.secondary_fittings.map(async (fitting) => await get_fitting_item(fitting) )),
            support_fittings: await Promise.all(doctrine.support_fittings.map(async (fitting) => await get_fitting_item(fitting) )),
            utility_fittings: await Promise.all((doctrine.utility_fittings ?? []).map(async (fitting) => await get_fitting_item(fitting) )),
            alts_fittings: await Promise.all((doctrine.alts_fittings ?? []).map(async (fitting) => await get_fitting_item(fitting) )),
            capitals_fittings: await Promise.all((doctrine.capitals_fittings ?? []).map(async (fitting) => await get_fitting_item(fitting) )),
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
        primary_fittings: await Promise.all(doctrine.primary_fittings.map(async (fitting) => await get_fitting_item(fitting) )),
        secondary_fittings: await Promise.all(doctrine.secondary_fittings.map(async (fitting) => await get_fitting_item(fitting) )),
        support_fittings: await Promise.all(doctrine.support_fittings.map(async (fitting) => await get_fitting_item(fitting) )),
        utility_fittings: await Promise.all((doctrine.utility_fittings ?? []).map(async (fitting) => await get_fitting_item(fitting) )),
        alts_fittings: await Promise.all((doctrine.alts_fittings ?? []).map(async (fitting) => await get_fitting_item(fitting) )),
        capitals_fittings: await Promise.all((doctrine.capitals_fittings ?? []).map(async (fitting) => await get_fitting_item(fitting) )),
        location_ids: doctrine.location_ids ?? [],
        retired: doctrine.retired ?? false,
    } as DoctrineType
}