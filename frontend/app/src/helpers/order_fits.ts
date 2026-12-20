/** m3 of the fitting for a number of hulls, to one decimal. */
export function fitting_volume(volume_m3: number, hulls: number): number {
    return Math.round(volume_m3 * Math.max(1, hulls) * 10) / 10
}
