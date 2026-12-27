// The examples of the backtest API as files for whoever is not TypeScript.
//   node --experimental-strip-types tests/exportBacktest3.mjs              writes tests/fixtures/backtest3.json (one example per route)
//   node --experimental-strip-types tests/exportBacktest3.mjs --run 3 53   prints a whole generated run: years, seed
import { writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { examples } from '../src/pages/dev/backtest3Examples.ts'
import { makeRun, snapshotOf } from '../src/pages/dev/backtest3Run.ts'

export const FIXTURE = new URL('./fixtures/backtest3.json', import.meta.url)
export const fixtureText = () => `${JSON.stringify(examples, null, 2)}\n`

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const [flag, years, seed] = process.argv.slice(2)
  if (flag === '--run') process.stdout.write(JSON.stringify(snapshotOf(makeRun({ years: Number(years ?? 3), seed: Number(seed ?? 53) }))))
  else writeFileSync(FIXTURE, fixtureText())
}
