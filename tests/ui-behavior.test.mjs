// S6: rendered-behavior replacements for the old source-string assertions.
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const htm = require('../vendor/react/htm.js')
const React = {
  Fragment: Symbol.for('react.fragment'),
  createElement: (type, props, ...children) => ({type, props: props || {}, children}),
  useState: value => [typeof value === 'function' ? value() : value, () => {}],
  useMemo: fn => fn(),
  useCallback: fn => fn,
  useEffect() {},
  useRef: () => ({current: null}),
}
globalThis.window = {React, htm, innerWidth: 1200, innerHeight: 800}
globalThis.document = {
  addEventListener() {}, removeEventListener() {},
  querySelector: () => null, getElementById: () => null,
}
globalThis.fetch = async () => ({json: async () => ({ok: true, jobs: [], items: [], docs: []})})

const {S} = await import('../components/shared.js')
const flatten = node => {
  if (typeof node === 'string' || typeof node === 'number') return [String(node)]
  if (Array.isArray(node)) return node.flatMap(flatten)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  if (typeof node.type === 'function') return flatten(node.type(node.props))
  const attrs = Object.values(node.props || {})
    .filter(v => typeof v === 'string' || typeof v === 'number').map(String)
  return [...attrs, ...flatten(node.children)]
}
const rendered = node => flatten(node).join(' ')
const nodesOf = node => {
  if (Array.isArray(node)) return node.flatMap(nodesOf)
  if (!node || typeof node !== 'object' || !('type' in node)) return []
  if (typeof node.type === 'function') return nodesOf(node.type(node.props))
  return [node, ...nodesOf(node.children)]
}
const baseItem = extra => ({slug: 'demo-direct', title: 'Demo', stage: 'ready',
  workflow: 'B', group: null, parent: null, duration: 0, input_files: [],
  outputs: [], bundle: null, ...extra})

const original = {items: S.items, docs: S.docs, groups: S.groups, jobs: S.jobs,
  category: S.category, playlist: S.playlist, filterStage: S.filterStage,
  filterType: S.filterType, hiddenVideos: S.hiddenVideos, hiddenDocs: S.hiddenDocs,
  hiddenPlaylists: S.hiddenPlaylists, badges: S.badges, reader: S.reader,
  current: S.current, activeTab: S.activeTab, currentDoc: S.currentDoc,
  leafOpen: S.leafOpen, intakeWorkflow: S.intakeWorkflow}

const {LibraryApp} = await import('../components/react-library.js')
const {Reader} = await import('../components/reader.js')
const {Intake} = await import('../components/intake.js')
const {Manual} = await import('../components/manual.js')
const {Trash} = await import('../components/trash.js')

try {
  // Workflow B rows are grouped under Documents, not Videos.
  S.items = [baseItem({})]
  S.docs = []; S.groups = []; S.jobs = []
  S.category = 'all'; S.playlist = 'all'; S.filterStage = 'all'; S.filterType = 'all'
  S.hiddenVideos = new Set(); S.hiddenDocs = new Set(); S.hiddenPlaylists = new Set()
  S.badges = {stages: {}, states: {}}
  let out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /Documents Documents num 1/, 'B item appears under Documents')
  assert.match(out, /Videos Videos num 0/, 'B item does not appear under Videos')
  console.log('workflow B category: OK')

  // Bundle copy describes one bundle and one collective output.
  S.items = [baseItem({bundle: 'documents',
    input_files: [{name: 'a.md'}, {name: 'b.md'}]})]
  out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /2 inputs in 1 bundle/)
  assert.match(out, /1 collective output/)
  console.log('bundle row copy: OK')

  // The Documents section's add button opens the intake in workflow B.
  let opened = null
  const actions = {openDrawer: (name, options) => { opened = {name, options} }}
  const addButtons = nodesOf(LibraryApp({actions}))
    .filter(n => n.type === 'button' && n.props['aria-label'] === 'Add run to Documents')
  assert.equal(addButtons.length, 1)
  await addButtons[0].props.onClick()
  assert.deepEqual(opened, {name: 'intake', options: {workflow: 'B'}})
  console.log('section add workflow: OK')

  // Empty library and row labels use plain language.
  S.items = []
  assert.match(rendered(LibraryApp({actions: {}})), /Nothing here yet\./)
  S.items = [baseItem({}), baseItem({slug: 'demo-a', workflow: 'A'})]
  assert.match(rendered(LibraryApp({actions: {}})), /Files only/)
  assert.match(rendered(LibraryApp({actions: {}})), /Video link/)
  console.log('plain library copy: OK')

  // Removed intake choices are absent from the rendered form.
  S.intakeWorkflow = 'A'
  const intakeOut = rendered(Intake({actions: {}}))
  assert.doesNotMatch(intakeOut, /hermesFlavor|opt-in/)
  const intakeNodes = nodesOf(Intake({actions: {}}))
  assert.ok(!intakeNodes.some(n => n.props && n.props.id === 'deep'))
  assert.ok(intakeNodes.some(n => n.props && n.props.id === 'isPlaylist'))
  console.log('intake choices: OK')

  // Reader renders real download links and splits input files from output.
  S.current = 'demo-direct'
  S.currentDoc = null
  S.activeTab = 'files'
  S.leafOpen = false
  S.reader = {title: 'Demo', kind: 'Output', text: '', outputType: 'guide',
    zip: '/api/zip?slug=demo-direct', files: [
      {name: 'a.md', path: 'inputs/a.md', bytes: 1024},
      {name: 'GUIDE.md', path: 'GUIDE.md', bytes: 2048},
    ]}
  const readerOut = rendered(Reader({actions: {}}))
  assert.match(readerOut, /Download all \(\.zip\)/)
  assert.match(readerOut, /Input bundle/)
  assert.match(readerOut, /Collective output/)
  const downloadLinks = nodesOf(Reader({actions: {}}))
    .filter(n => n.type === 'a' && n.props.download === 'a.md')
  assert.equal(downloadLinks.length, 2, 'each file row has a download link')
  console.log('reader files and downloads: OK')

  // Drawers contain no eyebrow kicker class.
  const manualOut = nodesOf(Manual({open: true}))
  const trashOut = nodesOf(Trash({open: true, actions: {}}))
  assert.ok(![...manualOut, ...trashOut].some(n =>
    String(n.props.className || '').includes('eyebrow')))
  console.log('drawer markup: OK')
} finally {
  Object.assign(S, original)
}
