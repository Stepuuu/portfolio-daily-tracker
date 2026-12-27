// The addresses of 看数据: the list, one stock, several beside each other.

/** Two to six fit beside each other. */
export const MOST_BESIDE = 6

export const LIST_PATH = '/backtest/data'
export const stockPath = (ticker: string): string => `${LIST_PATH}?ticker=${encodeURIComponent(ticker)}`
export const besidePath = (tickers: string[]): string => `${LIST_PATH}?tickers=${tickers.map(encodeURIComponent).join(',')}`
