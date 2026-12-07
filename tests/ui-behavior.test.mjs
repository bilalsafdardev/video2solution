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
  // One flat list: a Workflow B run appears once, and kind is a filter.
  S.items = [baseItem({})]
  S.docs = []; S.groups = []; S.jobs = []
  S.category = 'all'; S.playlist = 'all'; S.filterStage = 'all'; S.filterType = 'all'
  S.hiddenVideos = new Set(); S.hiddenDocs = new Set(); S.hiddenPlaylists = new Set()
  S.badges = {stages: {}, states: {}}
  let out = rendered(LibraryApp({actions: {}}))
  let articles = nodesOf(LibraryApp({actions: {}})).filter(n => n.type === 'article')
  assert.equal(articles.length, 1, 'the run appears exactly once, not per section')
  assert.match(out, /My files/, 'the row says it is a files run')
  S.category = 'long'
  out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /No runs match these filters/, 'videos kind excludes a files run')
  S.category = 'documents'
  out = rendered(LibraryApp({actions: {}}))
  articles = nodesOf(LibraryApp({actions: {}})).filter(n => n.type === 'article')
  assert.equal(articles.length, 1, 'documents kind includes the files run')
  S.category = 'all'
  console.log('flat list + kind filter: OK')

  // Bundle copy describes one bundle and one collective output.
  S.items = [baseItem({bundle: 'documents',
    input_files: [{name: 'a.md'}, {name: 'b.md'}]})]
  out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /2 inputs in 1 bundle/)
  assert.match(out, /1 collective output/)
  console.log('bundle row copy: OK')

  // D1: a later version of the same run shows a version chip.
  S.items = [baseItem({version: 2, version_count: 3})]
  out = rendered(LibraryApp({actions: {}}))
  assert.ok(nodesOf(LibraryApp({actions: {}})).some(n =>
    n.props && n.props.className === 'ver-chip' && n.props.title === 'Version 2 of 3'),
  'a rerun shows which version it is')
  console.log('version chip: OK')

  // A playlist is one batch header over its child runs; the child is the run.
  S.items = [baseItem({slug: 'p', title: 'My playlist', is_playlist: true, child_count: 1}),
             baseItem({slug: 'p-1', title: 'Lesson one', parent: 'p', is_playlist: true})]
  out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /My playlist/, 'the batch header shows')
  assert.match(out, /Lesson one/, 'the child run shows')
  assert.equal(nodesOf(LibraryApp({actions: {}})).filter(n => n.type === 'article').length, 1,
    'only the child is a run row')
  console.log('playlist batch: OK')

  // No per-section add buttons remain; the empty state explains how to start.
  S.items = []
  const emptyNodes = nodesOf(LibraryApp({actions: {}}))
  assert.ok(!emptyNodes.some(n => n.props && String(n.props['aria-label'] || '').startsWith('Add run')),
    'no per-section add buttons')
  assert.match(rendered(LibraryApp({actions: {}})), /No runs yet/)
  S.items = [baseItem({}), baseItem({slug: 'demo-a', workflow: 'A'})]
  assert.match(rendered(LibraryApp({actions: {}})), /My files/)
  assert.match(rendered(LibraryApp({actions: {}})), /Video link/)
  console.log('empty state + plain library copy: OK')

  // Removed intake choices are absent from the rendered form.
  S.intakeWorkflow = 'A'
  const intakeOut = rendered(Intake({actions: {}}))
  assert.doesNotMatch(intakeOut, /hermesFlavor|opt-in/)
  const intakeNodes = nodesOf(Intake({actions: {}}))
  assert.ok(!intakeNodes.some(n => n.props && n.props.id === 'deep'))
  assert.ok(intakeNodes.some(n => n.props && n.props.id === 'isPlaylist'))
  assert.ok(intakeNodes.some(n => n.props && n.props.name === 'workflow' && n.props.value === 'A'))
  assert.ok(intakeNodes.some(n => n.props && n.props.name === 'workflow' && n.props.value === 'B'))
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

  // D1: the reader can switch between saved versions of the deliverable.
  S.activeTab = 'output'
  S.reader = {title: 'Demo', kind: 'Output', text: 'current', outputType: 'guide',
    files: [], runId: 'run-2', versionRun: 'run-2',
    versions: [{run_id: 'run-1', version: 1, state: 'ready'},
               {run_id: 'run-2', version: 2, state: 'ready'}]}
  const versionNodes = nodesOf(Reader({actions: {}}))
  const picker = versionNodes.find(n => n.type === 'select'
    && n.props['aria-label'] === 'Deliverable version')
  assert.ok(picker, 'a version picker appears when there is more than one version')
  assert.equal(nodesOf(picker).filter(n => n.type === 'option').length, 2,
    'every version is an option')
  const current = nodesOf(picker).find(n => n.type === 'option' && n.props.value === 'run-2')
  assert.match(rendered(current), /current/, 'the picker marks the current version')
  console.log('reader version picker: OK')

  // Search is case-insensitive (S6 regression guard).
  S.items = [baseItem({title: 'Guide Demo'})]
  S.query = 'GUIDE'
  out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /Guide Demo/, 'capitalized query still matches lowercase title text')
  S.query = 'guide'
  out = rendered(LibraryApp({actions: {}}))
  assert.match(out, /Guide Demo/, 'lowercase query matches')
  S.query = ''
  console.log('search case-insensitive: OK')

  // Drawers contain no eyebrow kicker class.
  const manualOut = nodesOf(Manual({open: true}))
  const trashOut = nodesOf(Trash({open: true, actions: {}}))
  assert.ok(![...manualOut, ...trashOut].some(n =>
    String(n.props.className || '').includes('eyebrow')))
  console.log('drawer markup: OK')
} finally {
  Object.assign(S, original)
}
