import assert from 'node:assert/strict'

globalThis.window = {
  React: {createElement: () => {}, useEffect: () => {}, useRef: () => {}, useState: () => {}},
  htm: {bind: () => () => {}},
}

const {positionMenu} = await import('../components/dialogs.js')

assert.deepEqual(
  positionMenu({left: 20, right: 50, top: 20, bottom: 40}, 200, 120, 400, 500),
  {left: 20, top: 44},
)
assert.deepEqual(
  positionMenu({left: 280, right: 310, top: 250, bottom: 275}, 200, 200, 320, 320),
  {left: 108, top: 46},
)
