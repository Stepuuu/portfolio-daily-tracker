// 对话历史: the saved days of the conversation with the assistant, to read again or to continue. The days and the
// chosen one stand side by side; on a phone one of them at a time, with a way back. Every day is a query of its
// own, so an answer that arrives late never shows under another day.
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ChevronRight, Image as ImageIcon, MessageSquare, PlayCircle } from 'lucide-react'
import { Button, Dialog, EmptyState, IconButton, QueryState, cx, focusRing, numeric, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { conversationDay, conversationImage, conversationTime, fileSize, resumedMessages, type ConversationTurn } from '@/lib/conversationHistory'
import { busyHint } from '@/lib/conversationOps'
import { t } from '@/lib/i18n'
import { chatService, getApiErrorMessage } from '@/services/chat'
import { useAppStore } from '@/store'
import SafeMarkdown from './SafeMarkdown'

const CONVERSATIONS_KEY = ['chat', 'conversations'] as const

interface ConversationHistoryProps {
  isOpen: boolean
  onClose: () => void
}

export default function ConversationHistory({ isOpen, onClose }: ConversationHistoryProps) {
  return (
    <Dialog open={isOpen} onClose={onClose} title={t('对话历史')} size="lg" className="h-[80vh] max-w-6xl">
      <History onClose={onClose} />
    </Dialog>
  )
}

/** Mounted while the dialog is open, so the list is read again each time. */
function History({ onClose }: { onClose: () => void }) {
  const [date, setDate] = useState<string | null>(null)
  // Today's conversation grows while the chat is used: what was read before is shown at once and read again.
  const days = useQuery({ queryKey: CONVERSATIONS_KEY, queryFn: ({ signal }) => chatService.getConversations(signal), staleTime: 0 })
  const list = useRef<HTMLElement>(null)
  const back = useRef<HTMLButtonElement>(null)
  const last = useRef<string | null>(null)

  // On a phone the pane that had the focus is gone: it goes to the way back, and from there to the day it came
  // from. Where both panes are shown the way back is not, and focus() on it does nothing.
  useEffect(() => {
    if (date) back.current?.focus()
    else if (last.current) list.current?.querySelector<HTMLElement>(`[data-date="${last.current}"]`)?.focus()
    last.current = date
  }, [date])

  return (
    <div className="flex h-full min-h-0">
      <nav
        ref={list}
        aria-label={t('有记录的日期')}
        className={cx('w-full shrink-0 overflow-y-auto p-1 md:w-72 md:border-r md:border-line md:pr-4', date && 'max-md:hidden')}
      >
        <QueryState query={days} what={t('历史对话')} isEmpty={days.data?.length === 0} empty={<EmptyState icon={MessageSquare} title={t('还没有历史对话')} />}>
          <ul className="flex flex-col gap-1">
            {days.data?.map((day) => (
              <li key={day.date}>
                <button
                  type="button"
                  data-date={day.date}
                  aria-current={day.date === date || undefined}
                  onClick={() => setDate(day.date)}
                  className={cx(
                    'flex w-full items-center gap-2 rounded-md px-3 py-2 text-left transition-colors duration-[120ms]',
                    day.date === date ? 'bg-accent/15 text-fg' : 'text-fg-2 hover:bg-surface-2 hover:text-fg',
                    focusRing,
                  )}
                >
                  <span className={cx('min-w-0 flex-1', numeric)}>
                    <span className="block text-body">{conversationDay(day.date)}</span>
                    <span className="block text-caption text-fg-3">{fileSize(day.size)}</span>
                  </span>
                  <ChevronRight size={16} aria-hidden className="shrink-0 text-fg-3" />
                </button>
              </li>
            ))}
          </ul>
        </QueryState>
      </nav>
      <div className={cx('flex min-w-0 flex-1 flex-col md:pl-4', !date && 'max-md:hidden')}>
        {date ? (
          <>
            <div className="flex shrink-0 items-center gap-2 border-b border-line pb-3">
              <span className="-ml-2 md:hidden">
                <IconButton ref={back} icon={ArrowLeft} label={t('返回日期列表')} tipSide="bottom" tipAlign="start" onClick={() => setDate(null)} />
              </span>
              <h3 className={cx('min-w-0 flex-1 text-body font-medium text-fg', numeric)}>{conversationDay(date)}</h3>
              <Resume date={date} onDone={onClose} />
            </div>
            <Day key={date} date={date} />
          </>
        ) : days.data?.length ? (
          <EmptyState icon={MessageSquare} title={t('选择一天查看对话')} className="h-full" />
        ) : null}
      </div>
    </div>
  )
}

/** 继续此对话: the day becomes the conversation the assistant answers in, and the chat shows its messages. */
function Resume({ date, onDone }: { date: string; onDone: () => void }) {
  const setMessages = useAppStore((state) => state.setMessages)
  // A reply, a resume or a new conversation is already running (shared state, so it also holds after this dialog
  // was closed). Resuming now would replace the message list under it.
  const op = useAppStore((state) => state.conversationOp)
  const begin = useAppStore((state) => state.beginConversationOp)
  const finish = useAppStore((state) => state.finishConversationOp)
  // Resuming loads the conversation into the model's context: not in the demo or an unknown mode.
  const { readOnlyReason } = useAppMode()
  const loading = op.active?.kind === 'resume'
  const resume = async () => {
    if (readOnlyReason) return
    const token = begin('resume')
    if (token === null) return
    try {
      const { turns } = await chatService.loadConversation(date)
      // Superseded while waiting: the answer no longer belongs to the current conversation.
      if (!finish(token)) return
      setMessages(resumedMessages(turns))
      onDone()
    } catch (error) {
      console.error('Failed to resume conversation:', error)
      // A toast, not a line in the dialog: it may have been closed meanwhile.
      if (finish(token)) toast.warn(t('没能继续这天的对话：{reason}', { reason: getApiErrorMessage(error) }))
    }
  }
  return (
    <Button
      variant="primary"
      icon={PlayCircle}
      loading={loading}
      disabledReason={readOnlyReason ?? (loading ? undefined : busyHint(op) ?? undefined)}
      tipAlign="end"
      title={readOnlyReason || op.active ? undefined : t('把这天的对话载入助手，接着聊')}
      onClick={() => void resume()}
    >
      {t('继续此对话')}
    </Button>
  )
}

function Day({ date }: { date: string }) {
  const query = useQuery({
    queryKey: [...CONVERSATIONS_KEY, date], queryFn: ({ signal }) => chatService.getConversationByDate(date, signal), staleTime: 0,
  })
  const turns = query.data?.turns
  return (
    // Focusable: in the demo nothing in it is, and the keyboard must be able to scroll it.
    <div role="region" aria-label={t('{day}的对话', { day: conversationDay(date) })} tabIndex={0} className={cx('min-h-0 flex-1 overflow-y-auto rounded-sm px-1 py-4', focusRing)}>
      <QueryState query={query} what={t('这天的对话')} isEmpty={turns?.length === 0} empty={<EmptyState icon={MessageSquare} title={t('这天没有对话内容')} />}>
        <ol className="flex flex-col gap-4">
          {turns?.map((turn, index) => <Turn key={index} turn={turn} />)}
        </ol>
      </QueryState>
    </div>
  )
}

const BUBBLE = 'max-w-[85%] min-w-0 md:max-w-[70%]'

function Turn({ turn }: { turn: ConversationTurn }) {
  const time = <p className={cx('mb-1 text-caption text-fg-3', numeric)}>{conversationTime(turn.timestamp)}</p>
  const images = turn.image_paths ?? []
  return (
    <li className="flex flex-col gap-4">
      <div className={cx('self-end text-right', BUBBLE)}>
        {time}
        <div className="rounded-lg bg-accent p-3 text-left text-body text-accent-fg">
          <p className="whitespace-pre-wrap break-words">{turn.user}</p>
          {images.length > 0 ? (
            <div className={cx('mt-2 grid gap-2', images.length > 1 && 'grid-cols-2')}>
              {images.map((path, index) => (
                <a key={path} href={conversationImage(path)} target="_blank" rel="noopener noreferrer" className={cx('rounded-lg', focusRing, 'focus-visible:outline-accent-fg')}>
                  <img src={conversationImage(path)} alt={t('图片 {number}', { number: index + 1 })} className="max-h-40 max-w-full rounded-lg object-contain transition-opacity hover:opacity-80" />
                </a>
              ))}
            </div>
          ) : turn.images_count ? (
            <p className="mt-2 flex items-center gap-1 text-caption">
              <ImageIcon size={12} aria-hidden />
              {t('{count} 张图片（早期对话未保存缩略图）', { count: turn.images_count })}
            </p>
          ) : null}
        </div>
      </div>
      <div className={cx('self-start', BUBBLE)}>
        {time}
        <div className="overflow-x-auto break-words rounded-lg bg-surface-2 p-3 text-body text-fg">
          <SafeMarkdown>{turn.assistant}</SafeMarkdown>
        </div>
      </div>
    </li>
  )
}
