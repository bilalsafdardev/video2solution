// Live updates: SSE first, polling fallback.
// The server pushes `job` / `library` / `trash` events; each one triggers a
// jobsRefresh() so the library rows, badges and Stop button update without a
// full page reload. If EventSource is unavailable or the stream drops for good,
// we fall back to the original 1.2 s poll.
import { startPolling, jobsRefresh, setLiveStreamStatus, setJobStatus } from './jobs.js'

export function startLive({onTrash} = {}) {
  let source = null
  let polling = false
  let stopPolling = () => {}
  const fallback = () => {
    if (polling) return
    polling = true
    stopPolling = startPolling()
  }

  if (typeof EventSource === 'undefined') {
    fallback()
    return {stop: stopPolling, fallback}
  }
  try {
    source = new EventSource('/api/events')
  } catch (e) {
    fallback()
    return {stop: stopPolling, fallback}
  }

  source.onopen = () => { setLiveStreamStatus(); jobsRefresh(); stopPolling() }
  source.addEventListener('job', () => jobsRefresh())
  source.addEventListener('library', () => jobsRefresh())
  source.addEventListener('progress', event => {
    const data = JSON.parse(event.data)
    setJobStatus(String(data.message || 'Working…'))
  })
  source.addEventListener('trash', () => onTrash && onTrash())
  // EventSource reconnects by itself; polling is a safety net, not a replacement.
  source.onerror = () => {
    setLiveStreamStatus('Polling fallback active')
    fallback()
  }

  return {stop: () => { if (source) source.close(); stopPolling() }, fallback}
}
