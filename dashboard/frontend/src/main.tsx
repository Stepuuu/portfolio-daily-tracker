// The first file the page reads. The language has to be there before any module of the app is: labels in module-level
// tables are read when their module is. index.html has chosen it; the English words are a file of their own, which a
// Chinese page never asks for.
import { noteRename } from './features/performance/renamed'
import { language, setLanguage } from './lib/i18n'
import './styles/index.css'

// Before this version stores anything: did an earlier one leave something in this browser?
noteRename()

async function start(): Promise<void> {
  if (language() === 'en') {
    try {
      setLanguage('en', (await import('./i18n/en')).default)
    } catch (error) {
      // The file is gone (an update) or the network is: a Chinese page is better than none.
      console.error('[language]', error)
      setLanguage('zh')
      document.documentElement.lang = 'zh-CN'
    }
  }
  await import('./start')
}

void start()
