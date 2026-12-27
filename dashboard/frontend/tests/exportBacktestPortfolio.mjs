// The examples of the API of several stocks as a file for whoever is not TypeScript.
//   node --experimental-strip-types tests/exportBacktestPortfolio.mjs      writes tests/fixtures/backtestPortfolio.json (one example per route)
import { writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { examples } from '../src/pages/dev/backtestPortfolioExamples.ts'

export const FIXTURE = new URL('./fixtures/backtestPortfolio.json', import.meta.url)
/** Lists of plain values stay on one line: the lines of a result have a value for every day. */
export const fixtureText = () => `${JSON.stringify(examples, null, 1).replace(/\[\n\s+([^[\]{}]*?)\n\s*\]/g, (_, inner) => `[${inner.replace(/,\n\s+/g, ', ')}]`)}\n`

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) writeFileSync(FIXTURE, fixtureText())
