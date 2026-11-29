// S3: opening a citation loads the cited source and scrolls to the real line.
import assert from 'node:assert/strict'

const {S} = await import('../components/shared.js')
const {openCitation} = await import('../components/source-leaf.js')

const original = {current: S.current, currentDoc: S.currentDoc, leafOpen: S.leafOpen,
  leafText: S.leafText, leafName: S.leafName, leafTarget: S.leafTarget,
  leafStart: 1, notice: S.notice}
const paths = []
globalThis.fetch = async path => {
  paths.push(path)
  if (path.includes('reference.md')) {
    return {json: async () => ({ok: true, name: 'reference.md', text: 'line one\nline two'})}
  }
  return {json: async () => ({ok: false, error: 'not found'})}
}
try {
  S.current = 'demo'
  S.currentDoc = null
  S.leafOpen = false
  S.leafText = ''
  S.leafName = ''
  S.leafTarget = null
  S.leafStart = 1
  await openCitation('reference.md', 412)
  assert.deepEqual(paths, ['/api/source?slug=demo&name=reference.md'])
  assert.equal(S.leafText, 'line one\nline two')
  assert.equal(S.leafName, 'reference.md')
  assert.equal(S.leafOpen, true)
  assert.deepEqual(S.leafTarget, {name: 'reference.md', line: 412})
  assert.ok(S.leafStart === 401, 'a deep citation opens its 200-line window')

  await openCitation('missing.md', 3)
  assert.equal(S.leafName, 'reference.md', 'a failed lookup keeps the last good source')
  assert.match(S.notice, /not found/)
} finally {
  Object.assign(S, original)
}
console.log('citation source action: OK')
