import plugin from 'tailwindcss/plugin'

// Colour roles read the CSS variables in src/styles/tokens.css, so `bg-up/10` etc. work in both themes.
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  // Only the token roles change between themes; `dark:` is rarely needed.
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        // Legacy palette, still used by the pages that have not moved to the kit.
        primary: {
          50:  '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          300: '#93c5fd',
          400: '#60a5fa',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          800: '#1e40af',
          900: '#1e3a8a',
          950: '#172554',
        },
        bg: token('bg'),
        surface: { DEFAULT: token('surface'), 2: token('surface-2'), 3: token('surface-3') },
        line: { DEFAULT: token('border'), input: token('border-input') },
        fg: { DEFAULT: token('text'), 2: token('text-2'), 3: token('text-3') },
        accent: { DEFAULT: token('accent'), fg: token('accent-fg') },
        up: token('up'),
        down: token('down'),
        warn: token('warn'),
        // Further lines of a chart (fill, stroke and key swatches), never text or status.
        chart: { 2: token('chart-2'), 3: token('chart-3') },
      },
      // New names, so the default sizes used by legacy pages do not shift. In rem, so that they follow the text size the
      // browser is set to: 12/16, 13/20, 14/22, 16/24, 20/28, 24/32 and 32/40 px at the usual 16 px.
      fontSize: {
        caption: ['0.75rem', { lineHeight: '1rem' }],
        table: ['0.8125rem', { lineHeight: '1.25rem' }],
        body: ['0.875rem', { lineHeight: '1.375rem' }],
        title: ['1rem', { lineHeight: '1.5rem', fontWeight: '600' }],
        page: ['1.25rem', { lineHeight: '1.75rem', fontWeight: '600' }],
        figure: ['1.5rem', { lineHeight: '2rem', fontWeight: '600', letterSpacing: '-0.01em' }],
        // The one number a page leads with.
        display: ['2rem', { lineHeight: '2.5rem', fontWeight: '600', letterSpacing: '-0.015em' }],
      },
      fontFamily: {
        sans: [
          '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', '"PingFang SC"', '"Hiragino Sans GB"',
          '"Microsoft YaHei"', '"Noto Sans SC"', '"Noto Sans CJK SC"', 'sans-serif',
        ],
      },
      boxShadow: {
        overlay: 'var(--shadow-overlay)',
      },
      keyframes: {
        'ui-fade': { from: { opacity: '0' }, to: { opacity: '1' } },
        'ui-pop': { from: { opacity: '0', transform: 'translateY(4px) scale(0.98)' }, to: { opacity: '1', transform: 'none' } },
        'ui-slide': { from: { opacity: '0', transform: 'translateX(24px)' }, to: { opacity: '1', transform: 'none' } },
        'ui-flash-up': { from: { backgroundColor: 'rgb(var(--up) / 0.1)' }, to: { backgroundColor: 'transparent' } },
        'ui-flash-down': { from: { backgroundColor: 'rgb(var(--down) / 0.1)' }, to: { backgroundColor: 'transparent' } },
      },
      animation: {
        'fade-in': 'ui-fade 120ms ease-out both',
        // Skeletons appear only when loading takes longer than 200 ms.
        'delayed-in': 'ui-fade 160ms ease-out 200ms both',
        // No forwards fill: a filled transform keeps the element a containing block for position: fixed
        // descendants, so a list or menu placed on the screen inside a dialog would be placed in the dialog.
        'pop-in': 'ui-pop 120ms ease-out backwards',
        'slide-in': 'ui-slide 160ms ease-out backwards',
        'flash-up': 'ui-flash-up 800ms ease-out both',
        'flash-down': 'ui-flash-down 800ms ease-out both',
      },
    },
  },
  plugins: [
    // `coarse:` targets touch screens (bigger rows and hit areas). `cq-md:`, `cq-xl:` and `cq-2xl:` follow the width of
    // the nearest `[container-type:inline-size]` element instead of the screen, so a strip of figures fits whatever
    // space the sidebar or a column leaves it.
    plugin(({ addVariant }) => {
      addVariant('coarse', '@media (pointer: coarse)')
      addVariant('cq-md', '@container (min-width: 600px)')
      addVariant('cq-xl', '@container (min-width: 960px)')
      addVariant('cq-2xl', '@container (min-width: 1120px)')
    }),
  ],
}
