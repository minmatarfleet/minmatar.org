import type { LedCorporation } from '@dtypes/api.minmatar.org'
import { can, type GateContext } from '@helpers/gates'

/**
 * Who opens Corporation applications: its staff see every corporation, and a
 * corporation's CEO and directors see the ones they lead (#4111). Links is for
 * the staff only. The API checks every read again.
 */
export const can_open_applications = (gates: GateContext): boolean =>
    can(gates, 'applications.manage') || gates.led_corporations.length > 0

/** The only corporations to load applications for, or undefined for all of them. */
export const applications_corporations = (gates: GateContext): LedCorporation[] | undefined =>
    can(gates, 'applications.manage') ? undefined : gates.led_corporations
