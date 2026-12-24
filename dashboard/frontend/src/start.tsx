// Draws the application. main.tsx loads this file once the language is settled.
import React, { Component, ErrorInfo } from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import { isChunkError } from './components/shell/pageError'
import { queryDefaults } from './components/shell/queryDefaults'
import { followThemeColor } from './components/shell/themeColor'
import { followThemePreference } from './lib/theme'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

// index.html chose the theme before the first paint; from here a 跟随系统 preference follows the system.
followThemePreference()
followThemeColor()

class ErrorBoundary extends Component<{ children: React.ReactNode }, { error: Error | null }> {
  state = { error: null }
  static getDerivedStateFromError(error: Error) { return { error } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('[ErrorBoundary]', error, info) }
  render() {
    if (this.state.error) {
      // Outside the router and the kit (either may be what failed): plain elements on the theme tokens. A page that
      // fails is caught inside the app frame (components/shell/PageBoundary.tsx); this is for everything around it.
      const outdated = isChunkError(this.state.error)
      return (
        <div role="alert" className="min-h-screen bg-bg p-8 text-fg">
          <h1 className="text-page">{outdated ? t('已有新版本，请刷新') : t('页面出错了')}</h1>
          <p className="mt-2 text-body text-fg-2">
            {tx('{outdatedPart}刷新页面再试；问题持续时，把下面的错误信息附在问题反馈里。', { outdatedPart: outdated ? t('程序刚更新过，或网络中断：需要的文件没有读到。') : t('这一页没能显示。') })}
          </p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 h-8 rounded-md bg-accent px-3 text-body font-medium text-accent-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            {t('刷新页面')}
          </button>
          <pre className="mt-6 whitespace-pre-wrap break-words text-table text-warn">{String((this.state.error as Error).message)}</pre>
          <pre className="mt-4 whitespace-pre-wrap break-words text-caption text-fg-3">{String((this.state.error as Error).stack)}</pre>
        </div>
      )
    }
    return this.props.children
  }
}

const queryClient = new QueryClient({ defaultOptions: queryDefaults })

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </ErrorBoundary>
  </React.StrictMode>,
)
