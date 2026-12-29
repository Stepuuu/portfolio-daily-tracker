// The English texts by area. A text shared by several areas is in the first one of them.
import common from './common'
import shell from './shell'
import today from './today'
import market from './market'
import alerts from './alerts'
import plans from './plans'
import trades from './trades'
import ruleCheck from './ruleCheck'
import myRule from './myRule'
import facts from './facts'
import financials from './financials'
import microstructure from './microstructure'
import portfolioResearch from './portfolioResearch'
import ledger from './ledger'
import setup from './setup'
import performance from './performance'
import imports from './imports'
import review from './review'
import settings from './settings'
import backtest from './backtest'
import backtestRun from './backtestRun'
import backtestWrite from './backtestWrite'
import backtestData from './backtestData'
import backtestRecords from './backtestRecords'
import backtestCosts from './backtestCosts'
import backtestPortfolio from './backtestPortfolio'
import lab from './lab'
import reports from './reports'
import assistant from './assistant'

export default {
  ...common, ...shell, ...today, ...market, ...alerts, ...plans, ...trades, ...ruleCheck, ...myRule, ...facts, ...financials, ...portfolioResearch, ...microstructure, ...ledger, ...setup, ...performance, ...imports,
  ...review, ...settings, ...backtest, ...backtestRun, ...backtestWrite, ...backtestData, ...backtestRecords, ...backtestCosts, ...backtestPortfolio,
  ...lab, ...reports, ...assistant,
} as Record<string, string>
