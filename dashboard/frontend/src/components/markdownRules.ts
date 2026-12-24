// The parts of SafeMarkdown that work on the parsed text (the mdast tree) before it is drawn. Pure TypeScript:
// node tests load it. The plugins change the tree they are given, as remark expects.

/** What the plugins read and write of an mdast node. */
export interface MarkdownNode {
  type: string
  value?: string
  url?: string
  /** Headings: 1 to 6. */
  depth?: number
  children?: MarkdownNode[]
  data?: { hProperties?: Record<string, unknown> } & Record<string, unknown>
}

function walk(node: MarkdownNode, visit: (parent: MarkdownNode) => void): void {
  if (!node.children) return
  visit(node)
  for (const child of node.children) walk(child, visit)
}

const plainOf = (node: MarkdownNode): string => node.value ?? (node.children ?? []).map(plainOf).join('')

// Chinese text has no space after an address: "见 https://example.com/a，后续". The first character of these ranges
// ends it: CJK letters and punctuation, full-width forms, and the curly quotes and dashes Chinese text uses.
const CJK = /[\u2014\u2018-\u201d\u2026\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef]/

// The parser takes everything up to the next space for one address, so what is cut off may hold further ones.
const ADDRESS = /https?:\/\/[^\s\u2014\u2018-\u201d\u2026\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef]+/gi

function addressesIn(text: string): MarkdownNode[] {
  const out: MarkdownNode[] = []
  let last = 0
  for (const match of text.matchAll(ADDRESS)) {
    const url = match[0].replace(/[.,;:!?'")\]]+$/, '')
    if (!/^https?:\/\/[^/]/i.test(url)) continue
    if (match.index > last) out.push({ type: 'text', value: text.slice(last, match.index) })
    out.push({ type: 'link', url, children: [{ type: 'text', value: url }] })
    last = match.index + url.length
  }
  if (last < text.length) out.push({ type: 'text', value: text.slice(last) })
  return out
}

/** A bare address ends at the first Chinese or full-width character; the rest is text again. */
export function bareLinks() {
  return (tree: MarkdownNode) => walk(tree, (parent) => {
    parent.children = parent.children!.flatMap((node) => {
      const text = node.type === 'link' && node.children?.length === 1 && node.children[0].type === 'text' ? node.children[0].value ?? '' : ''
      const cut = text.search(CJK)
      // Only an address standing for itself: the words of a written link are its author's.
      if (cut <= 0 || !node.url?.endsWith(text)) return [node]
      const tail = text.slice(cut)
      const link = { ...node, url: node.url.slice(0, -tail.length), children: [{ type: 'text', value: text.slice(0, cut) }] }
      return [link, ...addressesIn(tail)]
    })
  })
}

/**
 * `**词：**后文` stays as typed in standard Markdown, because the closing marks follow punctuation and touch a letter.
 * Chinese text writes this all the time, so marks left over inside one run of text become bold. Code keeps its marks.
 */
export function leftoverStrong() {
  return (tree: MarkdownNode) => walk(tree, (parent) => {
    parent.children = parent.children!.flatMap((node) => {
      const value = node.type === 'text' ? node.value ?? '' : ''
      if (!value.includes('**')) return [node]
      const out: MarkdownNode[] = []
      let last = 0
      for (const match of value.matchAll(/\*\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*\*/g)) {
        if (match.index > last) out.push({ type: 'text', value: value.slice(last, match.index) })
        out.push({ type: 'strong', children: [{ type: 'text', value: match[1] }] })
        last = match.index + match[0].length
      }
      if (last < value.length) out.push({ type: 'text', value: value.slice(last) })
      return out
    })
  })
}

/** The deepest heading that is drawn; anything under it looks the same. */
const DEEPEST = 5

export interface HeadingOptions {
  /** The text is a section of a page: its largest heading becomes this level and the others follow. */
  largest?: number
  /** Headings get the ids `<id>-h1`, `<id>-h2` …, in order, so two with the same words differ. */
  id?: string
}

/**
 * Headings never outrank the page's own. Without `largest` each goes down one level (`#` is an h2): a reply that
 * is still arriving must not change the levels it already shows.
 */
export function headingLevels({ largest, id }: HeadingOptions = {}) {
  return (tree: MarkdownNode) => {
    const headings: MarkdownNode[] = []
    walk(tree, (parent) => headings.push(...parent.children!.filter((node) => node.type === 'heading')))
    const top = Math.min(...headings.map((node) => node.depth ?? 1))
    headings.forEach((node, index) => {
      const depth = node.depth ?? 1
      node.depth = Math.min(DEEPEST, largest === undefined ? depth + 1 : largest + depth - top)
      if (id && plainOf(node).trim()) node.data = { ...node.data, hProperties: { ...node.data?.hProperties, id: `${id}-h${index + 1}` } }
    })
  }
}

/** An address on another host. `//host` and `/\host` are, to a browser, whatever they look like. */
export function isExternal(href: string): boolean {
  return /^(?:https?:)?[\\/]{2}/i.test(href.trim())
}
