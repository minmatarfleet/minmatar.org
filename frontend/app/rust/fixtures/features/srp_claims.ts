import type { KillmailResolve, SRP, SrpFitCheck } from '@dtypes/api.minmatar.org'
import type { SrpLoss } from '@helpers/srp_claim'

const in_days = (days: number) => new Date(Date.now() + days * 24 * 60 * 60 * 1000).toISOString()

export const guardian_loss: SrpLoss = {
    killmail_id: 131000001,
    killmail_time: '2026-12-20T19:48:00Z',
    character_id: 2112000001,
    character_name: 'Rens Runner',
    ship_type_id: 11987,
    ship_name: 'Guardian',
    solar_system_name: 'Amamake',
    amount: 300_000_000,
    filed: false,
    status: 'available',
    reason: '',
    decided_at: null,
    expires_at: in_days(6.5),
}

export const three_losses: SrpLoss[] = [
    guardian_loss,
    { ...guardian_loss, killmail_id: 131000002, ship_type_id: 17726, ship_name: 'Tempest Fleet Issue', amount: 325_000_000 },
    { ...guardian_loss, killmail_id: 131000003, ship_type_id: 11961, ship_name: 'Huginn', amount: 200_000_000 },
]

/** One loss for each answer a pilot can get. */
export const every_answer: SrpLoss[] = [
    { ...guardian_loss, status: 'pending', filed: true },
    { ...three_losses[1], status: 'approved', filed: true, decided_at: '2026-12-21T10:00:00Z' },
    { ...guardian_loss, killmail_id: 131000004, ship_type_id: 12017, ship_name: 'Devoter', status: 'rejected', filed: true, reason: 'Not in the fleet when it died.', decided_at: '2026-12-21T10:00:00Z' },
    { ...three_losses[2], status: 'expired', expires_at: in_days(-1) },
    { ...guardian_loss, killmail_id: 131000005, ship_type_id: 585, ship_name: 'Slasher', amount: 0, status: 'not_covered', expires_at: null },
    { ...guardian_loss, killmail_id: 131000006, ship_type_id: 22474, ship_name: 'Damnation' },
]

export const one_module_different: SrpFitCheck = {
    status: 'different',
    fit_name: 'Guardian [FL33T]',
    missing: [{ type_id: 11269, name: 'Multispectrum Energized Membrane II', quantity: 1 }],
    extra: [{ type_id: 2048, name: 'Damage Control II', quantity: 1 }],
}

export const guardian_killmail: KillmailResolve = {
    killmail_id: guardian_loss.killmail_id,
    killmail_time: '2026-12-20T19:48:00Z',
    victim_character_id: guardian_loss.character_id,
    victim_character_name: guardian_loss.character_name,
    ship_type_id: 11987,
    ship_name: 'Guardian',
    solar_system_name: 'Amamake',
    amount: 300_000_000,
    filed: false,
    expired: false,
    expires_at: in_days(6.5),
    candidate_fleets: [],
    fleet_check: { in_fleet: true, problem: null, fit_check: { ...one_module_different, status: 'match', missing: [], extra: [] } },
}

export const guardian_claim = {
    id: 1,
    fleet_id: 3788,
    external_killmail_link: 'https://zkillboard.com/kill/131000001/',
    status: 'pending',
    character_id: 2112000002,
    character_name: 'Rens Alt',
    primary_character_id: 2112000001,
    primary_character_name: 'Rens Runner',
    ship_type_id: 11987,
    ship_name: 'Guardian',
    killmail_id: 131000001,
    killmail_time: '2026-12-20T19:48:00Z',
    solar_system_name: 'Amamake',
    amount: 300_000_000,
    is_corp_ship: false,
    corp_id: null,
    category: null,
    comments: 'Primary for their first volley. Fell before reps landed.',
    combat_log_id: 7,
    not_tracked_in_fleet: false,
    fit_check: one_module_different,
    can_deny: true,
} as unknown as SRP

export const approved_claim = { ...guardian_claim, status: 'approved', can_deny: false, approved_by_name: 'Ayla Ren', approved_at: '2026-12-21T10:00:00Z' } as SRP
export const paid_claim = { ...approved_claim, paid_by_name: 'Brin Oko', paid_at: '2026-12-21T10:05:00Z' } as SRP
/** Approved before January 2027: nobody wrote down who approved or paid. */
export const old_claim = { ...approved_claim, approved_by_name: null, approved_at: '2026-09-03T10:00:00Z' } as SRP

export const claims: SRP[] = [
    guardian_claim,
    { ...guardian_claim, id: 2, killmail_id: 131000002, character_name: 'Hek Roamer', ship_type_id: 17726, ship_name: 'Tempest Fleet Issue', amount: 325_000_000, fit_check: null },
    { ...guardian_claim, id: 3, killmail_id: 131000003, character_name: 'Dal Hauler', status: 'rejected', denial_reason: 'Wrong refit for this fleet.', denied_by_name: 'An FC', denied_at: '2026-12-21T10:00:00Z' },
]
