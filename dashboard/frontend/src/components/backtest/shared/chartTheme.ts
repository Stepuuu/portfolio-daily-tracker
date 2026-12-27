// The looks of the linked chart: colours from the tokens (the library paints a canvas, which cannot read CSS variables), the heights of
// its panes and the widths and styles of its lines. Pure TypeScript so node tests can load it.
import type { TokenName } from '../../../lib/theme.ts'

export type Tokens = Record<TokenName, string>

/** A token's hex with an opacity from 0 to 1. */
export const faded = (hex: string, opacity: number): string => `${hex}${Math.round(opacity * 255).toString(16).padStart(2, '0')}` // exact-ok: a colour

export type PaneId = 'price' | 'volume' | 'own' | 'net' | 'drawdown' | 'position'
export type ChartLayout = 'result' | 'data' | 'start'

/** Pixels. The dates stand under the last pane; a line of 1 px is between two panes. */
export const DATES = 28
const PANES: Record<ChartLayout, Record<'desk' | 'phone', Partial<Record<PaneId, number>>>> = {
  // At 1440 × 900 the tabs under the chart are still on the first screen: nobody looks for what does not show.
  result: { desk: { price: 218, net: 104, drawdown: 66, position: 32 }, phone: { price: 180, net: 80, drawdown: 60, position: 30 } },
  data: { desk: { price: 340, volume: 52 }, phone: { price: 200, volume: 44 } },
  start: { desk: { price: 300, volume: 52 }, phone: { price: 148, volume: 44 } },
}
const OWN = { desk: 80, phone: 62 }

/** The row of a pane's name and values, with the room around it. Nothing is drawn there: a label never lies on the line it describes. */
const LABEL = 21
/** That row as a share of a pane's height, as the library counts its margins. */
export const labelStrip = (height: number, rows = 1): number => Math.min(0.5, (LABEL + (rows - 1) * 16) / height)

export interface PaneSize { id: PaneId; height: number }

/** The panes from top to bottom; the pane of an own indicator stands right under the price. `tall`: what a high window has to give, most of it to the price. */
export function paneSizes(layout: ChartLayout, phone: boolean, own: boolean, tall = 0): PaneSize[] {
  const size = phone ? 'phone' : 'desk'
  const heights = PANES[layout][size]
  const forNet = heights.net ? Math.round(tall * 0.3) : 0 // exact-ok: pixels
  const more: Partial<Record<PaneId, number>> = { price: tall - forNet, net: forNet }
  return (['price', 'volume', 'own', 'net', 'drawdown', 'position'] as const)
    .map((id) => ({ id, height: id === 'own' ? (own ? OWN[size] : 0) : heights[id] ? heights[id] + (more[id] ?? 0) : 0 })).filter(({ height }) => height > 0)
}

/** The whole drawing: the panes, the lines between them and the dates. */
export const plotHeight = (panes: PaneSize[]): number => panes.reduce((sum, { height }) => sum + height, 0) + panes.length - 1 + DATES

/** Where each pane starts, from the top of the drawing. */
export function paneTops(panes: PaneSize[]): number[] {
  let top = 0
  return panes.map(({ height }) => {
    const mine = top
    top += height + 1
    return mine
  })
}

export type LineLook = { token: TokenName; width: 1 | 1.5 | 2; style: 'solid' | 'dotted' | 'dashed' }

export const OWN_LINE: LineLook = { token: 'accent', width: 2, style: 'solid' }
export const HOLD_LINE: LineLook = { token: 'text-3', width: 1, style: 'dashed' }
export const INDEX_LINE: LineLook = { token: 'text-3', width: 1, style: 'solid' }
export const PREVIOUS_LINE: LineLook = { token: 'chart-2', width: 1.5, style: 'solid' }

/** The method's own lines in their order. The accent stays with the net value and the trades; in the dark theme the third colour is close to it for a red-green colour-blind eye, so that line is dotted. */
const METHOD_LINES: LineLook[] = [
  { token: 'chart-2', width: 1.5, style: 'solid' }, { token: 'chart-3', width: 1.5, style: 'dotted' }, { token: 'text', width: 1, style: 'solid' },
  { token: 'text-3', width: 1, style: 'dashed' }, { token: 'border-input', width: 1, style: 'solid' },
]
export const methodLine = (index: number): LineLook => METHOD_LINES[index % METHOD_LINES.length]

export interface ChartColors {
  surface: string
  text: string
  faint: string
  grid: string
  up: string
  down: string
  close: string
  volume: string
  volumeShape: string
  accent: string
  warn: string
  event: string
  drawdown: { line: string; top: string; bottom: string }
  position: { line: string; top: string; bottom: string }
  crosshair: string
  tag: string
  band: string
  before: string
  start: string
}

export function chartColors(tokens: Tokens): ChartColors {
  return {
    surface: tokens.surface, text: tokens['text-2'], faint: tokens['text-3'], grid: tokens.border, up: tokens.up, down: tokens.down, close: tokens['text-2'],
    volume: faded(tokens['border-input'], 0.36), volumeShape: faded(tokens['border-input'], 0.2), accent: tokens.accent, warn: tokens.warn, event: tokens['text-2'],
    drawdown: { line: tokens.down, top: faded(tokens.down, 0.03), bottom: faded(tokens.down, 0.25) },
    position: { line: tokens['border-input'], top: faded(tokens['border-input'], 0.33), bottom: faded(tokens['border-input'], 0.13) },
    crosshair: tokens['border-input'], tag: tokens['text-2'], band: faded(tokens.accent, 0.1), before: faded(tokens['border-input'], 0.1),
    start: tokens['border-input'],
  }
}
