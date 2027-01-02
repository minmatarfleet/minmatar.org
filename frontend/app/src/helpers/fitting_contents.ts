/** What an opened fit shows: its slots for the ring, and its pods. Drones and cargo are in Copy fit only. */
import type { FittingGroup } from '@dtypes/layout_components'
import type { Fitting } from '@dtypes/api.minmatar.org'
import type { i18n } from '@helpers/i18n'
import { parse_eft_for_render, parse_pod } from '@helpers/fit_parser.ts'
import { ring_slots, type RingSlot } from '@helpers/fitting_ring'

type Translate = ReturnType<typeof i18n>['t']

export interface FittingContents {
    ship_name:  string
    slots:      RingSlot[]
    pods:       FittingGroup[]
}

export async function fitting_contents(fitting:Pick<Fitting, 'eft_format' | 'minimum_pod' | 'recommended_pod'>, t:Translate):Promise<FittingContents> {
    const parsed = await parse_eft_for_render(fitting.eft_format ?? '')
    const [minimum_pod, recommended_pod] = fitting.minimum_pod
        ? await Promise.all([parse_pod(fitting.minimum_pod), parse_pod(fitting.recommended_pod ?? '')])
        : [[], []]
    const pods:FittingGroup[] = [
        { key: 'minimum_pod', name: t('minimum_pod'), modules: minimum_pod },
        { key: 'recommended_pod', name: t('recommended_pod'), modules: recommended_pod },
    ]
    return {
        ship_name: parsed?.ship_name ?? '',
        slots: ring_slots(parsed),
        pods: pods.filter(({ modules }) => modules.length > 0),
    }
}
