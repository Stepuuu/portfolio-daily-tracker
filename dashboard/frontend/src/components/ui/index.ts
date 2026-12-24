// The shared UI kit. Pages import from '@/components/ui'; see /__ui (development builds) for every
// component in every state. Colours come from src/styles/tokens.css, numbers from src/lib/format.ts.
export { Button, IconButton, TipBubble, buttonClass, type ButtonProps, type ButtonSize, type ButtonVariant, type IconButtonProps } from './Button'
export { Page, type PageProps } from './Page'
export { Panel, PageHeader, type PanelFold, type PanelProps, type PageHeaderProps } from './Panel'
export { DotLine, type DotLineProps } from './DotLine'
export { wrapText } from './wrapText'
export { Stat, StatStrip, StatGroup, Badge, type StatProps, type StatTone, type BadgeTone } from './Stat'
export { LongValue, type LongValueProps } from './LongValue'
export { DataTable, type Column, type DataTableProps, type GroupBy } from './DataTable'
export { Field, useFieldControl, useFieldLabelId, useFieldReport, type FieldProps } from './Field'
export {
  Input, NumberInput, MoneyInput, Select, Textarea, Checkbox, DateInput,
  type InputProps, type NumberInputProps, type MoneyInputProps, type SelectProps, type SelectOption, type CheckboxProps,
} from './inputs'
export { SegmentedControl, Tabs, type SegmentedControlProps, type SegmentOption, type TabItem, type TabsProps } from './Tabs'
export { Dialog, Drawer, type DialogProps, type DialogSize } from './Dialog'
export { Popover, type PopoverProps } from './Popover'
export { ScrollBox } from './ScrollBox'
export { EmptyState, Skeleton, TableSkeleton, InlineAlert, type EmptyStateProps, type InlineAlertProps } from './feedback'
export { MethodNote, type MethodNoteProps } from './MethodNote'
export { QueryState, type QueryLike, type QueryStateProps } from './QueryState'
export {
  ChartFrame, LineKey, LINE_STROKE, LINE_FILL, LINE_WIDTH, lineDash, CHART_TOP, CHART_AXIS, CHART_UNDER, FrameHeight, usePlotHeight,
  type ChartFrameProps, type ChartLegendItem, type LineTone,
} from './ChartFrame'
export { ChartTip, ChartTipRow, dayLabel, readoutHeight, type ChartTipProps, type ChartTipRowProps } from './ChartTip'
export { TimeSeries, type SeriesDetail, type SeriesLine, type SeriesLive, type SeriesMarker, type TimeSeriesProps } from './TimeSeries'
export { MonthlyHeatmap, type HeatmapMonth, type HeatmapYear, type MonthlyHeatmapProps } from './MonthlyHeatmap'
export { BarList, type BarListItem, type BarListProps } from './BarList'
export { useWidth, useCrosshair, type Crosshair, type CrosshairOptions } from './chartHooks'
export { Toaster } from './Toaster'
export { toast } from '@/lib/toast'
export { useTheme, useTokens, useMediaQuery } from './hooks'
export { cx, focusRing, numeric, touchArea } from './cx'
