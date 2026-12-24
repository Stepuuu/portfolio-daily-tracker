import { memo, useMemo, type ComponentProps, type ReactNode } from 'react'
import ReactMarkdown, { defaultUrlTransform } from 'react-markdown'
import type { Components, Options } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ImageOff } from 'lucide-react'
import { classifyImageSrc } from '@/lib/imagePolicy'
import { ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import { bareLinks, headingLevels, isExternal, leftoverStrong } from './markdownRules'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

// Markdown renderer for model output. Use this instead of <ReactMarkdown> directly.
//
// - An image is loaded only from /api/ on this origin or from a data:image URL (src/lib/imagePolicy.ts). A remote
//   image is replaced by a link, so nothing is fetched from another host unless the user clicks it.
// - Raw HTML in the text is not rendered at all: react-markdown shows it as text.
// - A link to another host opens in a new tab and tells that host nothing about this page. An address the
//   library refuses (javascript: and the like) is not a link.
// - Text as Chinese writers type it: `**词：**后文` is bold, `30~40%` is not struck out, and a bare address ends
//   where the Chinese text goes on (markdownRules.ts).

type Density = 'compact' | 'reading'

/** What differs between a chat bubble and a page of reading. */
const SPACE: Record<Density, { root: string; block: string; list: string; heading: Record<'h2' | 'h3' | 'h4' | 'h5', string>; cell: string }> = {
  compact: {
    root: 'break-words',
    block: 'my-2',
    list: 'my-2 flex flex-col gap-1 pl-5',
    heading: { h2: 'mb-1 mt-4 text-title', h3: 'mb-1 mt-3 text-body font-semibold', h4: 'mb-1 mt-3 text-body font-semibold', h5: 'mb-1 mt-2 text-table font-semibold' },
    cell: 'px-2 py-1',
  },
  reading: {
    root: 'break-words text-body leading-7',
    // Lines of about 72 Latin characters, 40 Chinese ones; a table may take the full width.
    block: 'my-3 max-w-[72ch]',
    list: 'my-3 flex max-w-[72ch] flex-col gap-2 pl-5',
    heading: { h2: 'mb-2 mt-8 text-page', h3: 'mb-2 mt-7 text-title', h4: 'mb-1 mt-5 text-body font-semibold', h5: 'mb-1 mt-4 text-table font-semibold text-fg-2' },
    cell: 'px-3 py-1.5',
  },
}

/** Characters a table cell keeps on one line. */
const ONE_LINE = 14

interface TextNode { value?: string; children?: unknown[] }
const lengthOf = (node: unknown): number => {
  const { value, children } = (node ?? {}) as TextNode
  return typeof value === 'string' ? value.length : (children ?? []).reduce<number>((sum, child) => sum + lengthOf(child), 0)
}

function image({ src, alt, title }: ComponentProps<'img'>) {
  const decision = classifyImageSrc(src)
  if (decision.kind === 'image') {
    return <img src={decision.src} alt={alt ?? ''} title={title} className="max-w-full rounded-lg" />
  }
  const label = alt ? t('图片：{alt}', { alt }) : t('图片')
  if (decision.kind === 'link') {
    return (
      <a
        href={decision.href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        referrerPolicy="no-referrer"
        title={t('外部图片未自动加载。点击会在新标签页打开该地址。')}
        className={cx('inline-flex max-w-full items-center gap-1 break-all rounded-sm text-accent underline underline-offset-4', focusRing)}
      >
        <ImageOff className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
        {tx('{label}（外部图片，未加载）：{href}', { label, href: decision.href })}
      </a>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 text-fg-3">
      <ImageOff className="h-4 w-4 flex-shrink-0" aria-hidden="true" />
      {tx('{label}（地址不受支持，未加载）', { label })}
    </span>
  )
}

function componentsFor(density: Density): Components {
  const space = SPACE[density]
  const heading = (Tag: 'h2' | 'h3' | 'h4' | 'h5') => ({ id, children }: { id?: string; children?: ReactNode }) => (
    <Tag id={id} tabIndex={id ? -1 : undefined} className={cx('scroll-mt-14 leading-6 text-fg outline-none first:mt-0', space.heading[Tag], density === 'reading' && 'max-w-[72ch]')}>
      {children}
    </Tag>
  )
  return {
    img: image,
    h2: heading('h2'),
    h3: heading('h3'),
    h4: heading('h4'),
    h5: heading('h5'),
    p: ({ children }) => <p className={cx(space.block, 'first:mt-0 last:mb-0')}>{children}</p>,
    // A ticked list (`- [ ]`) brings its own boxes instead of dots.
    ul: ({ className, children }) => (
      <ul className={cx(space.list, className?.includes('contains-task-list') ? 'list-none pl-1' : 'list-disc', 'marker:text-fg-3 first:mt-0 last:mb-0')}>{children}</ul>
    ),
    ol: ({ start, children }) => <ol start={start} className={cx(space.list, 'list-decimal marker:text-fg-3 first:mt-0 last:mb-0', numeric)}>{children}</ol>,
    blockquote: ({ children }) => <blockquote className={cx(space.block, 'border-l-2 border-line-input/60 pl-3 text-fg-2')}>{children}</blockquote>,
    hr: () => <hr className="my-4 border-line" />,
    strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
    a: ({ href, title, children }) => {
      if (!href) return <span>{children}</span>
      const outside = isExternal(href) ? { target: '_blank', rel: 'noopener noreferrer nofollow', referrerPolicy: 'no-referrer' as const } : {}
      return <a href={href} title={title} {...outside} className={cx('rounded-sm text-accent underline underline-offset-4', '[overflow-wrap:anywhere]', focusRing)}>{children}</a>
    },
    code: ({ children }) => <code className="rounded bg-fg/[.06] px-1 py-0.5 text-table [overflow-wrap:anywhere]">{children}</code>,
    // The box scrolls, not the page; the inner code drops the look of code inside a sentence.
    pre: ({ children }) => (
      <pre className="my-3 overflow-x-auto rounded-md border border-line bg-bg p-3 text-table [&>code]:bg-transparent [&>code]:p-0 [&>code]:[overflow-wrap:normal]">{children}</pre>
    ),
    table: ({ children }) => (
      <ScrollBox label={t('表格，可左右滚动')} className="my-3 w-fit max-w-full rounded-md border border-line">
        <table className={cx('border-collapse text-table', numeric)}>{children}</table>
      </ScrollBox>
    ),
    thead: ({ children }) => <thead className="border-b border-line bg-surface-2 text-fg-2">{children}</thead>,
    tr: ({ children }) => <tr className="border-b border-line last:border-b-0">{children}</tr>,
    th: ({ style, children }) => <th style={style} className={cx('whitespace-nowrap text-left font-medium', space.cell)}>{children}</th>,
    // A short cell stays on one line; prose wraps at a readable width instead of a few letters per line on a phone.
    td: ({ node, style, children }) => (
      <td style={style} className={cx('text-left align-top', lengthOf(node) > ONE_LINE ? 'min-w-[12em] max-w-[26em]' : 'whitespace-nowrap', space.cell)}>{children}</td>
    ),
  }
}

const COMPONENTS: Record<Density, Components> = { compact: componentsFor('compact'), reading: componentsFor('reading') }

// react-markdown removes data: URLs before a component sees them. Image sources are passed
// through untouched so the img component above can apply the policy to the original value;
// every other URL (links) keeps the library's default sanitising.
function urlTransform(url: string, key: string, node: { tagName: string }): string {
  if (key === 'src' && node.tagName === 'img') return url
  return defaultUrlTransform(url)
}

export interface SafeMarkdownProps {
  children: string
  /** 'compact' for a chat bubble or a panel (default); 'reading' for pages of text, lines of about 72 characters. */
  density?: Density
  /**
   * The id of the page section this text belongs to. Its largest heading is then an h3, under the section's own h2,
   * and headings get the ids `<headingId>-h1`, `<headingId>-h2` … for a table of contents.
   */
  headingId?: string
}

function SafeMarkdown({ children, density = 'compact', headingId }: SafeMarkdownProps) {
  const options = useMemo<Pick<Options, 'remarkPlugins' | 'remarkRehypeOptions'>>(() => ({
    remarkPlugins: [
      [remarkGfm, { singleTilde: false }], bareLinks, leftoverStrong, [headingLevels, { id: headingId, largest: headingId ? 3 : undefined }],
    ],
    // Footnotes of two sections on one page must not share their ids.
    remarkRehypeOptions: { footnoteLabel: t('注释'), footnoteBackLabel: t('回到正文'), clobberPrefix: headingId ? `${headingId}-` : 'note-' },
  }), [headingId])
  return (
    <div className={cx('min-w-0', SPACE[density].root)}>
      <ReactMarkdown {...options} components={COMPONENTS[density]} urlTransform={urlTransform}>
        {children}
      </ReactMarkdown>
    </div>
  )
}

// The text is parsed again only when it changes, not whenever the page around it draws (typing in the chat field).
export default memo(SafeMarkdown)
