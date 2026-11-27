import { readFile } from "node:fs/promises"
import assert from "node:assert/strict"
import { playlistCount } from "../components/library-count.js"

const library = await readFile(new URL("../components/react-library.js", import.meta.url), "utf8")
assert.match(library, /playlistCount\(groups\[c\[0\]\]\)/,
  "React library must use the playlist-count helper")

const rows = [
  { slug: "course", is_playlist: true, parent: "" },
  { slug: "lesson-1", is_playlist: true, parent: "course" },
  { slug: "lesson-2", is_playlist: true, parent: "course" },
]
assert.equal(playlistCount(rows), 1, "only the playlist parent is a playlist")
console.log("playlist count helper: OK")
