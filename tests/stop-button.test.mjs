import assert from 'node:assert/strict'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const htm = require('../vendor/react/htm.js')
const React = {
  Fragment: Symbol.for('react.fragment'),
  createElement: (type, props, ...children) => ({ type, props, children }),
  useEffect() {},
  useState(value) { return [value, () => {}] },
}
globalThis.window = { React, htm }

const { S } = await import('../components/shared.js')
const { ReactApp } = await import('../components/react-app.js')
const originalJobs = S.jobs
const originalJobId = S.jobId

try {
  S.jobs = [{ id: 'one', state: 'running' }, { id: 'two', state: 'stopping' }]
  S.jobId = null
  const tree = ReactApp({ actions: {} })
  const visit = node => {
    if (Array.isArray(node)) return node.flatMap(visit)
    if (!node || typeof node !== 'object') return []
    return [node, ...visit(node.children || []), ...visit(node.props?.children || [])]
  }
  const button = visit(tree).find(node =>
    node.type === 'button' && node.props?.['aria-label'] === 'Stop active run')
  assert.ok(button, 'active jobs should render the Stop button')
  assert.equal(button.children.join(''), '■ Stop 2')
} finally {
  S.jobs = originalJobs
  S.jobId = originalJobId
}
