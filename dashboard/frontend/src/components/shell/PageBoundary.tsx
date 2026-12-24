// Around every page inside the app frame: a page that cannot be loaded or drawn leaves the navigation, the header
// and the assistant working, and says what to do. An outdated page (its file is gone after an update) reloads the
// app once by itself, never over an open dialog or a message being written (pageError.ts).
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Button, Panel } from '@/components/ui'
import { claimReload, isChunkError } from './pageError'
import { t } from '@/lib/i18n'

interface PageBoundaryProps {
  /** The address shown: another one gives the page a new start. */
  place: string
  /** Something beside the page (the assistant): named in the message, and never reloaded without being asked, as the
   * page next to it may hold a form that is being filled in. */
  part?: string
  children: ReactNode
}

interface State {
  error: unknown
  failed: boolean
  reloading: boolean
}

function sessionStore(): Storage | undefined {
  try {
    return window.sessionStorage
  } catch {
    return undefined
  }
}

/** A dialog is open, or the assistant's input holds text: a reload would throw it away. */
export function writing(): boolean {
  if (document.querySelector('dialog[open]')) return true
  return Array.from(document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('aside input[type="text"], aside textarea')).some((field) => field.value.trim() !== '')
}

export class PageBoundary extends Component<PageBoundaryProps, State> {
  state: State = { error: null, failed: false, reloading: false }

  static getDerivedStateFromError(error: unknown): Partial<State> {
    return { error, failed: true }
  }

  componentDidCatch(error: unknown, info: ErrorInfo) {
    console.error('[PageBoundary]', error, info.componentStack)
    if (!this.props.part && isChunkError(error) && !writing()) void this.reloadOnce(error)
  }

  /** Reloads into the new build when the server answers: a reload with the network or the server gone would lose the app. */
  private async reloadOnce(error: unknown) {
    this.setState({ reloading: true })
    const reachable = await fetch(window.location.pathname, { cache: 'no-store' }).then((answer) => answer.ok, () => false)
    // Meanwhile the person may have gone to another page or opened a dialog.
    if (this.state.error !== error) return
    if (reachable && claimReload(sessionStore(), Date.now(), writing())) window.location.reload()
    else this.setState({ reloading: false })
  }

  componentDidUpdate(previous: PageBoundaryProps) {
    if (this.state.failed && previous.place !== this.props.place) this.setState({ error: null, failed: false, reloading: false })
  }

  render() {
    const { error, failed, reloading } = this.state
    if (!failed) return this.props.children
    if (reloading) return <p role="status" className="text-body text-fg-3">{t('已有新版本，正在刷新…')}</p>
    const outdated = isChunkError(error)
    const part = this.props.part ?? t('这一页')
    const others = this.props.part ? t('页面') : t('其他页面和助手')
    // Beside a page that has its own heading, and inside a frame without room around it.
    const Heading = this.props.part ? 'h2' : 'h1'
    const reload = <Button variant="primary" icon={RefreshCw} onClick={() => window.location.reload()}>{t('刷新')}</Button>
    const message = (
      <Panel aria-label={t('{part}没有显示', { part })} className="max-w-[640px]">
        <div role="alert" className="flex items-start gap-3 text-body">
          <AlertTriangle size={18} aria-hidden className="mt-0.5 shrink-0 text-warn" />
          <div className="min-w-0 flex-1">
            <Heading className="text-title text-fg">{outdated ? t('已有新版本，请刷新') : t('{part}没能显示', { part })}</Heading>
            <p className="mt-1 text-fg-2">
              {outdated
                ? t('{part}的文件没有读到：多半是程序刚更新过，也可能是网络中断。{others}可以继续用；刷新前请先保存正在填写的内容。', { part, others })
                : t('显示时出错了。{others}可以继续用。再试一次；问题持续时，把下面的错误信息附在问题反馈里。', { others })}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {!outdated && <Button onClick={() => this.setState({ error: null, failed: false })}>{t('再试一次')}</Button>}
              {reload}
            </div>
            {!outdated && (
              <pre className="mt-4 max-h-40 overflow-auto whitespace-pre-wrap border-t border-line pt-3 font-sans text-caption text-fg-3 [overflow-wrap:anywhere]">
                {error instanceof Error ? error.message : String(error)}
              </pre>
            )}
          </div>
        </div>
      </Panel>
    )
    return this.props.part ? <div className="p-4">{message}</div> : message
  }
}
