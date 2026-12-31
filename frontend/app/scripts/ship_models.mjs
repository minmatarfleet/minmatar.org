#!/usr/bin/env node
// Which hulls have a 3D model light enough for the fitting ring, written to src/data/ship_models.json.
// Asks EstamelGG's EVE Model Gallery how large each hull's model is; downloads none. Run it after CCP adds
// a hull and its cut-out (cutout_ships.py), from frontend/app:
//
//     node scripts/ship_models.mjs

import { readFileSync, writeFileSync } from 'node:fs'

const MAX_BYTES = 5_000_000
const AT_ONCE = 8

const data = (name) => new URL(`../src/data/${name}.json`, import.meta.url)
const hulls = JSON.parse(readFileSync(data('ship_cutouts'), 'utf8'))
const queue = [...hulls]
const light = []
const heavy = []
const missing = []

async function ask() {
    while (queue.length > 0) {
        const id = queue.shift()
        const response = await fetch(`https://estamelgg.github.io/EVE_Model_Gallery/models/${id}_lite.glb`, { method: 'HEAD' })
        if (response.status === 404) missing.push(id)
        else if (!response.ok) throw new Error(`${id}: HTTP ${response.status}`)
        else (Number(response.headers.get('content-length')) <= MAX_BYTES ? light : heavy).push(id)
    }
}

await Promise.all(Array.from({ length: AT_ONCE }, ask))
writeFileSync(data('ship_models'), `${JSON.stringify(light.sort((a, b) => a - b))}\n`)
console.log(`${light.length} light enough, ${heavy.length} too heavy, ${missing.length} with no model`)
