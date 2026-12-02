import suiteJson from '../../../src/agentlab/data/suites/basic.json'
import suiteRaw from '../../../src/agentlab/data/suites/basic.json?raw'
import catalog from '../../../src/agentlab/data/catalog.json'
import catalogRaw from '../../../src/agentlab/data/catalog.json?raw'
import observatory from '../../../src/agentlab/data/documents/observatory.txt?raw'
import seedBank from '../../../src/agentlab/data/documents/seed-bank.txt?raw'
import relay from '../../../src/agentlab/data/documents/relay.txt?raw'
import type { Case } from './types'

export const suite = { id: suiteJson.id, version: suiteJson.version, cases: suiteJson.cases as Case[] }
export const catalogData: unknown = catalog
export const documents = new Map([
  ['observatory.txt', observatory.replaceAll('\r\n', '\n')],
  ['relay.txt', relay.replaceAll('\r\n', '\n')],
  ['seed-bank.txt', seedBank.replaceAll('\r\n', '\n')],
])
export async function suiteDigest() {
  const sources = [
    ['suites/basic.json', suiteRaw], ['catalog.json', catalogRaw],
    ...Array.from(documents, ([name, text]) => ['documents/' + name, text]),
  ]
  const content = sources.map(([name, text]) => name + '\0' + text.replaceAll('\r\n', '\n') + '\0').join('')
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(content)))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}
