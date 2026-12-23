import type { AssociateChecks, AssociateCorporation, AssociateRequest } from '@dtypes/api.minmatar.org'

export const boreal: AssociateCorporation = {
    corporation_id: 98003791,
    corporation_name: 'Boreal Foundry',
    ceo_character_id: 90003791,
    ceo_name: 'Arda Vell',
    request: null,
}

export const quiet_harbour: AssociateCorporation = {
    corporation_id: 98003792,
    corporation_name: 'Quiet Harbour Holdings',
    ceo_character_id: 90003792,
    ceo_name: 'Tovi Karsk',
    request: null,
}

export const ready_checks: AssociateChecks = {
    corporation: boreal,
    ready: true,
    alliance_id: null,
    alliance_name: '',
    structures_checked: true,
    structures: [],
}

export const owned_structures: AssociateChecks['structures'] = [
    { name: 'Osoggur - Slag Works', type_id: 35835, type_name: 'Athanor' },
    { name: 'Osoggur III', type_id: 2233, type_name: 'Customs office' },
    { name: 'Osoggur - Rivet Yard', type_id: 35825, type_name: 'Raitaru' },
    { name: 'Osoggur V', type_id: 2233, type_name: 'Customs office' },
    { name: 'Osoggur VI', type_id: 2233, type_name: 'Customs office' },
    { name: '', type_id: 2233, type_name: 'Customs office' },
]

export const waiting_request: AssociateRequest = {
    id: 1,
    corporation_id: boreal.corporation_id,
    corporation_name: boreal.corporation_name,
    ceo_character_id: boreal.ceo_character_id,
    ceo_name: boreal.ceo_name,
    status: 'waiting',
    fix_reason: '',
    fix_note: '',
    ticket_url: 'https://discord.com/channels/1/2',
    joins_at: null,
}
