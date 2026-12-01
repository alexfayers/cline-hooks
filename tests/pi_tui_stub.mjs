// Stands in for @earendil-works/pi-tui in the harness: widths are string lengths outside <tag> markers, and a cut text ends in "...".
const TAG = /(<\/?\w+>)/
export const visibleWidth = (text) => text.split(TAG).reduce((sum, part) => sum + (TAG.test(part) ? 0 : part.length), 0)
export const truncateToWidth = (text, width, ellipsis = '...') => {
  if (visibleWidth(text) <= width) return text
  let left = Math.max(0, width - ellipsis.length)
  let out = ''
  for (const part of text.split(TAG)) {
    if (TAG.test(part)) out += part
    else {
      out += part.slice(0, left)
      left = Math.max(0, left - part.length)
    }
  }
  return out + ellipsis
}
