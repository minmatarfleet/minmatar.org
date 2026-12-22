import { readFileSync } from 'node:fs'

/**
 * Put `.env.BUILDONLY`'s settings into `env`, as `export $(cat .env.BUILDONLY)`
 * does in the npm scripts: each `NAME=value` line, value kept as written.
 * vitest.config.ts calls it so `npx vitest` runs with the same settings as
 * `npm run test`.
 */
export function load_build_env(path: string | URL, env: Record<string, string | undefined> = process.env) {
	for (const line of readFileSync(path, 'utf8').split('\n')) {
		const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$/)
		if (match) env[match[1]] = match[2].trim()
	}
	return env
}
