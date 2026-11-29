// Open a citation's real source line in the reader's source leaf.
import {S, api, notify, say} from './shared.js'

export const WINDOW = 200

export async function openCitation(name, line) {
  const source = String(name || '')
  const targetLine = Math.max(1, Number(line) || 1)
  if (!S.current || S.currentDoc) {
    say('The source leaf is available for run deliverables only.', 'err')
    return
  }
  try {
    if (!S.leafText || S.leafName !== source) {
      const result = await api('/api/source?slug=' + encodeURIComponent(S.current)
                               + '&name=' + encodeURIComponent(source))
      if (!result.ok) {
        say('Source not available: ' + source + ' (' + (result.error || 'not found') + ')', 'err')
        return
      }
      S.leafText = result.text || ''
      S.leafName = source
    }
    S.leafTarget = {name: source, line: targetLine}
    S.leafStart = Math.max(1, Math.floor((targetLine - 1) / WINDOW) * WINDOW + 1)
    S.leafOpen = true
  } catch (error) {
    say('Could not open source: ' + error.message, 'err')
  }
  notify()
}
