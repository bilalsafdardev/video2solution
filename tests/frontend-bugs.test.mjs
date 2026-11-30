// S6: behavior tests for the three small frontend bugs.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const htm = require('../vendor/react/htm.js')
const React = {
  Fragment: Symbol.for('react.fragment'),
  createElement: (type, props, ...children) => ({type, props: props || {}, children}),
  useState: value => [value, () => {}],
  useEffect() {},
  useRef: () => ({current: null}),
}
globalThis.window = {React, htm}
globalThis.document = {
  addEventListener() {}, removeEventListener() {}, querySelector: () => null,
}
globalThis.fetch = async () => ({json: async () => ({ok: true, jobs: [], items: []})})

const {S} = await import('../components/shared.js')
const texts = node => {
  if (typeof node === 'string' || typeof node === 'number') return [String(node)]
  if (Array.isArray(node)) return node.flatMap(texts)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  const props = Object.values(node.props || {})
    .filter(value => typeof value === 'string' || typeof value === 'number')
    .map(String)
  return [...props, ...texts(node.children)]
}

// 1. a capitalised query must still match the lowercased item JSON.
{
  const original = {items: S.items, docs: S.docs, groups: S.groups, query: S.query,
    category: S.category, playlist: S.playlist, filterStage: S.filterStage,
    hiddenVideos: S.hiddenVideos, hiddenDocs: S.hiddenDocs, badges: S.badges, jobs: S.jobs}
  try {
    S.items = [{slug: 'guide-one', title: 'Guide to setup', stage: 'ready', workflow: 'A',
      duration: 0, input_files: [], outputs: [], bundle: null, parent: null, group: null}]
    S.docs = []
    S.groups = []
    S.jobs = []
    S.query = 'Guide'
    S.category = 'all'
    S.playlist = 'all'
    S.filterStage = 'all'
    S.hiddenVideos = new Set()
    S.hiddenDocs = new Set()
    S.badges = {stages: {}, states: {}}
    const {LibraryApp} = await import('../components/react-library.js')
    const rendered = texts(LibraryApp({actions: {}})).join(' ')
    assert.match(rendered, /guide-one/, 'capital-G query should find the item row')
  } finally {
    Object.assign(S, original)
  }
  console.log('capitalised search: OK')
}

const childText = node => {
  if (typeof node === 'string' || typeof node === 'number') return [String(node)]
  if (Array.isArray(node)) return node.flatMap(childText)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  return childText(node.children)
}

// 2. the reader shows the title once, even in the Source leaf.
{
  const original = {reader: S.reader, activeTab: S.activeTab, leafOpen: S.leafOpen,
    leafName: S.leafName, leafText: S.leafText, leafTarget: S.leafTarget,
    leafStart: S.leafStart, currentDoc: S.currentDoc, current: S.current}
  try {
    const title = 'A & B <Guide>'
    S.reader = {title, kind: 'Output', text: 'body\n', outputType: 'guide', files: [],
      warnings: []}
    S.activeTab = 'output'
    S.leafOpen = true
    S.leafName = 'transcript.md'
    S.leafText = 'line one'
    S.leafTarget = null
    S.leafStart = 1
    S.currentDoc = null
    S.current = 'demo'
    const {Reader} = await import('../components/reader.js')
    const shown = childText(Reader({actions: {}})).filter(t => t.includes(title))
    assert.equal(shown.length, 1, 'the title must appear once in the reader')
  } finally {
    Object.assign(S, original)
  }
  console.log('reader title once: OK')
}

// 3. reconnecting the stream stops the polling fallback.
{
  let started = 0
  let stopped = 0
  const realSet = globalThis.setInterval
  const realClear = globalThis.clearInterval
  globalThis.setInterval = (...args) => { started++; return realSet(...args) }
  globalThis.clearInterval = id => { stopped++; return realClear(id) }
  class FakeSource {
    constructor(url) { this.url = url; FakeSource.instance = this; this.listeners = {} }
    addEventListener(name, fn) { this.listeners[name] = fn }
    close() { this.closed = true }
  }
  globalThis.EventSource = FakeSource
  try {
    const {startLive} = await import('../components/live.js')
    const live = startLive()
    FakeSource.instance.onerror()
    assert.ok(started > 0, 'a dropped stream starts the fallback poll')
    FakeSource.instance.onopen()
    assert.ok(stopped > 0, 'a reconnect must stop the fallback poll')
    live.stop()
  } finally {
    globalThis.setInterval = realSet
    globalThis.clearInterval = realClear
  }
  console.log('polling stops on reconnect: OK')
}
