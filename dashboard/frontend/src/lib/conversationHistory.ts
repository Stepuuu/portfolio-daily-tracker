// The saved conversations with the assistant (对话历史): what the list and a day show, and the messages a
// continued day puts back into the chat. Pure TypeScript, so node tests can load it.
import type { ChatMessage } from '../types/index.ts'
import { locale } from './i18n.ts'

/** One saved day, as GET /api/chat/conversations lists it. */
export interface ConversationFile {
  /** YYYY-MM-DD. */
  date: string
  file: string
  size: number
}

export interface ConversationTurn {
  timestamp: string
  user: string
  assistant: string
  images_count?: number
  image_paths?: string[]
}

/** The address of a picture that was sent with a question. */
export const conversationImage = (path: string) => `/api/chat/conversation-images/${path}`

/** "2026年12月22日星期二"; in English "Tuesday, December 22, 2026". The day itself, not midnight UTC, which is the day before west of Greenwich. */
export function conversationDay(date: string): string {
  const day = new Date(`${date}T00:00:00`)
  return Number.isNaN(day.getTime()) ? date : day.toLocaleDateString(locale() === 'en' ? 'en-US' : 'zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })
}

/** "10:05"; empty when the turn has no readable time. */
export function conversationTime(timestamp: string): string {
  const time = new Date(timestamp)
  return Number.isNaN(time.getTime()) ? '' : time.toLocaleTimeString(locale() === 'en' ? 'en-GB' : 'zh-CN', { hour: '2-digit', minute: '2-digit' })
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** The messages of the chat when a saved day is continued: every question with its pictures, and its answer. */
export function resumedMessages(turns: ConversationTurn[]): ChatMessage[] {
  return turns.flatMap((turn) => {
    const question: ChatMessage = { role: 'user', content: turn.user, timestamp: turn.timestamp }
    if (turn.image_paths?.length) question.images = turn.image_paths.map(conversationImage)
    return [question, { role: 'assistant', content: turn.assistant, timestamp: turn.timestamp }]
  })
}
