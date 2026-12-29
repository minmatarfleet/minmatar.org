import type { LedCorporation } from '@dtypes/api.minmatar.org'
import { can, type GateContext } from '@helpers/gates'

/**
 * Who opens Corporation applications: its staff see every corporation, and a
 * corporation's CEO and directors see the ones they lead (#4111). Links is for
 * the staff only. The API checks every read again.
 */
export const can_open_applications = (gates: GateContext): boolean =>
    can(gates, 'applications.manage') || gates.led_corporations.length > 0

/** Whose applications to load. */
export interface ApplicationsScope {
    /** The alliance's corporations. */
    alliance: boolean;
    /** The ones the reader leads: an associate corporation isn't in the alliance's list. */
    led:      LedCorporation[];
}

export const applications_scope = (gates: GateContext): ApplicationsScope => ({
    alliance: can(gates, 'applications.manage'),
    led: gates.led_corporations,
})
