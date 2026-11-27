import assert from 'node:assert/strict'
import { S, displayedStage, statusBadge } from '../components/shared.js'

const originalJobs = S.jobs
try {
  S.jobs = []
  assert.equal(displayedStage({slug: 'stale-item', stage: 'transcribing'}), 'interrupted')
  assert.match(statusBadge('interrupted'), /state-interrupted">Interrupted/)

  S.jobs = [{slug: 'active-item', state: 'running'}]
  assert.equal(displayedStage({slug: 'active-item', stage: 'transcribing'}), 'transcribing')
  assert.equal(displayedStage({slug: 'ready-item', stage: 'ready'}), 'ready')
} finally {
  S.jobs = originalJobs
}
