import { get_module_props } from '@helpers/sde/modules'
import { get_item_id, get_item_category } from '@helpers/sde/items'
import { split_offline } from '@helpers/eft'

import type { Module, ShipFitting, CargoItem } from '@dtypes/layout_components';
import { get_ship_fitting_capabilities } from '@helpers/sde/ships'

/** EFT to the fitting renderer's slot layout (uses the SDE for slot data). For plain EFT parsing use @helpers/eft. */
export async function parse_eft_for_render(fitting_eft: string) {
    type EFTSection = 'name' | 'low' | 'med' | 'high' | 'rigs' | 'subsystem' | 'service' | 'skip-drones' | 'drones' | 'cargo'
    let EFTSections:EFTSection[] = [ 'name', 'low', 'med', 'high', 'rigs', 'subsystem', 'service', 'drones', 'cargo' ]
    let has_subsystem = false
    let ship_fitting:ShipFitting | null = null
    let section:EFTSection | null = null
    const TRANSLATE = {
        'low': 'low_slots',
        'med': 'med_slots',
        'high': 'high_slots',
        'rigs' :'rig_slots',
        'subsystem': 'subsystem_slots',
        'service': 'service_slots',
        'drones': 'drones',
        'cargo': 'cargohold',
    }

    const SHIP_SLOTS = {
        'high': 'High power',
        'med': 'Medium power',
        'low': 'Low power',
        'rigs': 'Rig Slot',
        'subsystem': 'Sub System',
        'service': 'Service Slot',
    }

    const EMPTY_SLOTS_TAGS = {
        'low': '[Empty Low slot]',
        'med' : '[Empty Med slot]',
        'high' : '[Empty High slot]',
        'rigs' : '[Empty Rig slot]',
        'subsystem' : '[Empty Subsystem slot]',
        'service' : '[Empty Service slot]',
    }

    const lines = fitting_eft.split('\n')
    for (let i in lines) {
        const { line, offline } = split_offline(lines[i].trim())

        if (!section && line.startsWith('[') && line.endsWith(']')) {
            const ship_name = line.slice(1,-1).split(',')[0].trim()

            const ship_capbalitities = await get_ship_fitting_capabilities(ship_name)

            ship_fitting = {
                name: line.slice(1,-1).split(',')[1].trim(),
                ship_name: ship_name,
                capabilities: ship_capbalitities
            }

            has_subsystem = ship_capbalitities?.subsystem_slots ? true : false
            
            if (!has_subsystem)
                EFTSections = EFTSections.filter( (section) => section !== 'subsystem' )
            // Only structures have a service rack.
            if (!ship_capbalitities?.service_slots)
                EFTSections = EFTSections.filter( (section) => section !== 'service' )

            section = 'name'
            continue
        }

        if (line === '' && section) {
            if (section !== 'cargo' && section !== 'drones')
                section = EFTSections[EFTSections.indexOf(section) + 1]
            
            continue
        }

        if (!section) continue

        let module_name:string = line.split(',')[0]

        // A "Name xN" line is never a service module: the fit left the rack out.
        if (section === 'service' && /\sx\d+$/.test(line))
            section = 'drones'

        if (section === 'drones' || section === 'cargo') {
            let words:string[] = line.split(' ')
            const inline_amount_string:string = words.pop() as string
            let amount:number = parseInt(inline_amount_string.substring(1))

            if (isNaN(amount)) {
                amount = 1
            } else {
                module_name = words.join(' ')
            }

            const item_id = await get_item_id(module_name) ?? 0

            if (section === 'drones' && await get_item_category(item_id) !== 'Drone')
                section = 'cargo'

            if (ship_fitting) {
                if (!ship_fitting[TRANSLATE[section]])
                ship_fitting[TRANSLATE[section]] = []

                // EFT can list one type on several lines ("Einherji I x6" four times): show it once with the total.
                const listed = ship_fitting[TRANSLATE[section]].find((item) => item.name === module_name)
                if (listed)
                    listed.amount += amount
                else
                    ship_fitting[TRANSLATE[section]].push({
                        id: await get_item_id(module_name),
                        name: module_name,
                        amount: amount,
                    })
            }
        } else {
            if (section === 'name')
                section = 'low'

            if (ship_fitting && !ship_fitting[TRANSLATE[section]])
                ship_fitting[TRANSLATE[section]] = []

            if (module_name === EMPTY_SLOTS_TAGS[section]) {
                if (ship_fitting)
                    ship_fitting[TRANSLATE[section]].push(null)
            } else {
                const module:Module | null = await get_module_props(module_name)

                if (module && (SHIP_SLOTS[section] !== module.slot_name))
                    throw new Error(`Error parsing EFT: Module "${module_name}" is not ${SHIP_SLOTS[section]}`);

                if (ship_fitting) {
                    ship_fitting[TRANSLATE[section]].push(
                        module
                        ?
                        { ...module, ...(offline && { offline }) }
                        :
                        {
                            id: await get_item_id(module_name),
                            name: module_name,
                            meta_name: 'Tech I',
                            slot_name: SHIP_SLOTS[section],
                            ...(offline && { offline }),
                        }
                    )
                }
            }
        }
    }

    return ship_fitting
}

export async function parse_pod(pod:string) {
    if (pod === '')
        return []

    const implants = pod.split('\r\n')    

    return await Promise.all(implants.map(async implant => {
        return {
            id: await get_item_id(implant),
            name: implant,
        } as CargoItem
    }))
}

/*const cached_get_module_props = cachePromise(get_module_props)
const cached_get_item_id = cachePromise(get_item_id)*/