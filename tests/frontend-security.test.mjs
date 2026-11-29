// S1: frontend never renders remote thumbnails and always sends the launch token.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const htm = require('../vendor/react/htm.js')
const React = {
  Fragment: Symbol.for('react.fragment'),
  createElement: (type, props, ...children) => ({type, props: props || {}, children}),
  useEffect() {},
  useState(value) { return [value, () => {}] },
  useRef: () => ({current: null}),
}
globalThis.window = {React, htm}
globalThis.document = {querySelector: () => ({content: 'launch-token'})}
const fetched = []
globalThis.fetch = async (path, options) => {
  fetched.push({path, options})
  return {json: async () => ({ok: true})}
}

const {S, post, api} = await import('../components/shared.js')
const {LibraryApp} = await import('../components/react-library.js')
const visit = node => {
  if (Array.isArray(node)) return node.flatMap(visit)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  const rendered = typeof node.type === 'function' ? visit(node.type(node.props)) : []
  return [node, ...rendered, ...visit(node.children)]
}
const original = {items: S.items, docs: S.docs, groups: S.groups, badges: S.badges,
  jobs: S.jobs, category: S.category, currentDoc: S.currentDoc, query: S.query}
try {
  S.items = [{slug: 'remote', title: 'Remote thumb', workflow: 'A', stage: 'ready',
    thumbnail: 'https://i.ytimg.com/vi/abc/hqdefault.jpg'}]
  S.docs = []
  S.groups = {}
  S.badges = {stages: {}, states: {}}
  S.jobs = []
  S.category = 'all'
  S.currentDoc = null
  S.query = ''
  const nodes = visit(LibraryApp({actions: {}}))
  const images = nodes.filter(n => n.type === 'img')
  assert.deepEqual(images, [], 'no remote <img> in library rows')
  assert.ok(nodes.some(n => String(n.props.className || '').includes('thumb-accent')),
    'rows use the local accent bar')

  await post('/api/groups', {name: 'x'})
  await api('/api/library', {method: 'GET'})
  assert.equal(fetched[0].options.headers['X-V2S-Token'], 'launch-token')
  assert.equal(fetched[0].options.headers['Content-Type'], 'application/json')
  assert.equal(fetched[1].options.headers['X-V2S-Token'], undefined,
    'GET requests do not need a token header')
} finally {
  Object.assign(S, original)
}
console.log('frontend security: OK')
