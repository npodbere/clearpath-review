export type DiffPart = { kind: 'same' | 'added' | 'removed'; text: string }

// Above this many comparisons, show the changed middle as one replacement instead of a word
// diff, so a huge rewrite can't freeze the page.
const MAX_CELLS = 2_000_000

/** Words and the spaces between them, so a diff never splits a word. */
function tokens(text: string): string[] {
  return text.split(/(\s+)/).filter((t) => t !== '')
}

/**
 * A word-level diff of `before` → `after`, for "what changed since you last looked". Common
 * text at both ends is matched first (most edits are small), then the middle is compared word
 * by word (longest common subsequence).
 */
export function diffWords(before: string, after: string): DiffPart[] {
  const a = tokens(before)
  const b = tokens(after)
  let start = 0
  while (start < a.length && start < b.length && a[start] === b[start]) start++
  let endA = a.length
  let endB = b.length
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--
    endB--
  }

  const parts: DiffPart[] = []
  const push = (kind: DiffPart['kind'], text: string) => {
    if (!text) return
    const last = parts[parts.length - 1]
    if (last && last.kind === kind) last.text += text
    else parts.push({ kind, text })
  }

  push('same', a.slice(0, start).join(''))
  const midA = a.slice(start, endA)
  const midB = b.slice(start, endB)
  if (midA.length * midB.length > MAX_CELLS) {
    push('removed', midA.join(''))
    push('added', midB.join(''))
  } else {
    // lengths[i][j] = longest common subsequence of midA[i:] and midB[j:]
    const cols = midB.length + 1
    const lengths = new Uint32Array((midA.length + 1) * cols)
    for (let i = midA.length - 1; i >= 0; i--) {
      for (let j = midB.length - 1; j >= 0; j--) {
        lengths[i * cols + j] =
          midA[i] === midB[j] ? lengths[(i + 1) * cols + j + 1] + 1 : Math.max(lengths[(i + 1) * cols + j], lengths[i * cols + j + 1])
      }
    }
    let i = 0
    let j = 0
    while (i < midA.length && j < midB.length) {
      if (midA[i] === midB[j]) {
        push('same', midA[i])
        i++
        j++
      } else if (lengths[(i + 1) * cols + j] >= lengths[i * cols + j + 1]) {
        push('removed', midA[i++])
      } else {
        push('added', midB[j++])
      }
    }
    push('removed', midA.slice(i).join(''))
    push('added', midB.slice(j).join(''))
  }
  push('same', a.slice(endA).join(''))
  return parts
}
