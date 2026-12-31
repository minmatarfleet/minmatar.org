/** The 3D ships of the fitting ring (FittingShipModel.astro), from EstamelGG's EVE Model Gallery. */
import models from '@/data/ship_models.json'

/** Loaded only when a model is shown: it is 235 KB. */
export const MODEL_VIEWER = 'https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js'

/** Large screens with a mouse, where motion is allowed. */
export const SHIP_MODEL_SCREEN = '(min-width: 60.01rem) and (hover: hover) and (prefers-reduced-motion: no-preference)'

const MODELS = new Set<number>(models)

/** The hull's 3D model, or null where there is none or it is over 5 MB (`scripts/ship_models.mjs`). */
export const ship_model_url = (ship_id:number):string | null =>
    MODELS.has(ship_id) ? `https://estamelgg.github.io/EVE_Model_Gallery/models/${ship_id}_lite.glb` : null
