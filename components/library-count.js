export function playlistCount(rows) {
  return rows.filter((row) => row.is_playlist && !row.parent).length
}
