// S2: URL-only duplicates must count as one file, not zero.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const htm = require('../vendor/react/htm.js')
const values = ['A', 'https://www.youtube.com/watch?v=abc', 'Make notes', 'auto',
  'prompt', false, 'parallel', false, false, false, false]
let index = 0
const React = {
  Fragment: Symbol.for('react.fragment'),
  createElement: (type, props, ...children) => ({type, props: props || {}, children}),
  useEffect() {},
  useRef: () => ({current: null}),
  useState: () => [values[index++], () => {}],
}
globalThis.window = {React, htm}
globalThis.document = {getElementById: () => null, querySelector: () => null}
globalThis.fetch = async () => ({json: async () => ({ok: true, duplicate_url: true})})

const {S} = await import('../components/shared.js')
const {Intake} = await import('../components/intake.js')
const visit = node => {
  if (Array.isArray(node)) return node.flatMap(visit)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  return [node, ...visit(node.children)]
}
const textOf = node => {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(textOf).join('')
  if (!node || typeof node !== 'object') return ''
  return (node.children || []).map(textOf).join('')
}
const original = {selectedFiles: S.selectedFiles, notice: S.notice, noticeKind: S.noticeKind}
try {
  S.selectedFiles = []
  S.notice = ''
  const nodes = visit(Intake({actions: {}}))
  const run = nodes.find(n => n.type === 'button' && textOf(n).includes('Run workflow'))
  assert.ok(run, 'run button exists')
  await run.props.onClick()
  assert.match(S.notice, /1 file\(s\)/, 'a URL-only duplicate counts as one file')
} finally {
  Object.assign(S, original)
}
console.log('duplicate message count: OK')
