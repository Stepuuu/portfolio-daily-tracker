// Run from the repository root: node --experimental-strip-types --test "dashboard/frontend/tests/*.test.mjs"
// What a finished experiment says about itself.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { register } from 'node:module';
import test, { after } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { baselineName, labConclusion, maeNote, separateStretches } from '../src/features/lab/conclusion.ts';
import { experimentText, templateName } from '../src/features/lab/names.ts';
import { keptQuestion, ownText, questionFor, questionOf, shownQuestion } from '../src/features/lab/texts.ts';
import { setLanguage } from '../src/lib/i18n.ts';
import common from '../src/i18n/en/common.ts';
import words from '../src/i18n/en/lab.ts';

register('./renderHooks.mjs', import.meta.url);
const { default: LabResult, netValues, resultTarget } = await import('../src/components/lab/LabResult.tsx');

const FIGURES = {
  improvement: 6.4, validationImprovement: 3.1, samples: 900, stocks: 2, horizon: 5,
  lookback: 20, target: 'forward_return', synthetic: false,
};
const say = (part) => labConclusion({ ...FIGURES, ...part });

test('the conclusion goes the way the test figure goes', () => {
  assert.match(say({}).text, /比直接猜平均值好 6\.4%/);
  assert.match(say({ improvement: -3.34 }).text, /比直接猜平均值差 3\.3%，不能据此判断有预测能力/);
  for (const improvement of [0, 0.04, -0.04]) assert.match(say({ improvement }).text, /差不多，不能据此判断有预测能力/);
  for (const improvement of [null, NaN]) assert.match(say({ improvement }).text, /不能判断模型有没有预测能力/);
  for (const improvement of [-80, -3, -0.06]) assert.doesNotMatch(say({ improvement }).text, /好 /);
});

test('a better result on thin evidence says why it is thin', () => {
  assert.deepEqual(say({}).thin, []);
  assert.match(say({}).text, /换一段时间或换几只股票再看/);
  // 350 predictions of 5 days for 2 stocks are 35 stretches; for 20 days they are 8.
  assert.equal(separateStretches({ samples: 350, stocks: 2, horizon: 5 }), 35);
  const few = say({ samples: 350, horizon: 20 });
  assert.match(few.text, /证据不足：测试期只有约 8 段互不重叠的预测期，还不能说明有预测能力/);
  assert.match(say({ validationImprovement: -1 }).text, /证据不足：验证期并没有更好/);
  assert.match(say({ improvement: 1.2 }).text, /证据不足：差距很小/);
  assert.equal(say({ samples: 350, horizon: 20, validationImprovement: -1, improvement: 1 }).thin.length, 3);
});

test('made-up data is named in the same breath', () => {
  for (const improvement of [5, -5, 0, null]) assert.match(say({ improvement, synthetic: true }).text, /合成的演示数据，只用来学习方法。$/);
});

test('the baseline and the error are explained for what was predicted', () => {
  assert.equal(baselineName('forward_volatility', 20), '直接沿用最近 20 天的波动');
  assert.equal(baselineName('something_new', 20), '简单基线');
  assert.match(maeNote('forward_return', 0.0191), /实际收益率之间差距的平均值.*例如 0\.0191 就是平均差 1\.91 个百分点/);
  assert.doesNotMatch(maeNote('something_new', 0.5), /例如/);
});

const RUN = {
  id: 'run_fictional', status: 'completed', created_at: '2026-01-05T08:00:00Z',
  request: { template_id: 'momentum', objective: '虚构问题', params: { horizon: 5, lookback: 20 }, dataset_id: 'ds_x' },
  result: {
    template: 'momentum', dataset: { synthetic: false },
    metrics: {
      test: { improvement_pct: 4.2, model_mae: 0.019, baseline_mae: 0.0198, samples: 100 },
      validation: { improvement_pct: 2, model_mae: 0.02, samples: 90 },
    },
    manifest: { symbols: ['CODE-A', 'CODE-B'], config: { horizon: 5, lookback: 20, target: 'forward_return' }, algorithm_version: 'x' },
    equity: [{ date: '2025-01-02', strategy: 1, benchmark: 1 }, { date: '2025-01-03', strategy: 1.01, benchmark: null }, { date: '2025-01-06', strategy: 1.02, benchmark: 0.99 }],
    warnings: ['Mixed markets: CN, HK. Trading days, costs and currencies differ; the combined curve uses only the days all of them traded.'],
    lessons: [], results: {},
  },
};

test('a result opens with its conclusion, then the figures, and says how rough the curve is', () => {
  const html = renderToStaticMarkup(createElement(LabResult, { run: RUN }));
  const at = (text) => { const index = html.indexOf(text); assert.ok(index >= 0, text); return index; };
  assert.ok(at('比直接猜平均值好 4.2%') < at('测试误差 MAE'));
  at('证据不足：测试期只有约 10 段');
  at('MAE（平均绝对误差）是');
  at('测试期净值与基准');
  at('粗略模拟：不含整手、T+1、涨跌停和印花税');
  at('数据里混有 A 股、港股');
  assert.ok(!html.includes('Mixed markets'));
});

test('the curve keeps a missing day as a gap and needs two days', () => {
  const curve = netValues(RUN.result.equity);
  assert.deepEqual(curve.dates, ['2025-01-02', '2025-01-03', '2025-01-06']);
  assert.deepEqual(curve.benchmark.values, [1, null, 0.99]);
  assert.equal(curve.benchmark.text[1], null);
  assert.equal(netValues(RUN.result.equity.slice(0, 1)), null);
  assert.equal(netValues(undefined), null);
});

test('a result made before the target was recorded is read by its template', () => {
  const old = (template_id) => resultTarget({ ...RUN, request: { ...RUN.request, template_id }, result: { manifest: {} } });
  assert.equal(old('volatility'), 'forward_volatility');
  assert.equal(old('mean_reversion'), 'forward_return');
  assert.equal(old('plugin_x'), 'plugin_x');
});

test('the lab draws its controls and charts with the kit', () => {
  const dir = new URL('../src/components/lab/', import.meta.url);
  const files = [...readdirSync(dir).map((name) => new URL(name, dir)), new URL('../src/pages/ResearchLab.tsx', import.meta.url)];
  for (const file of files) {
    const source = readFileSync(file, 'utf8');
    assert.doesNotMatch(source, /from ['"]recharts['"]|inputClass|<select[\s>]|<textarea[\s>]|经典回测工具/, file.pathname);
  }
});

test('an experiment\'s settings are words, not keys and bare numbers', () => {
  assert.equal(experimentText({ template_id: 'momentum', lookback: 20, horizon: 5 }), '价格动量 · 看过去 20 天 · 预测后 5 天');
  assert.equal(experimentText({ template: 'volatility' }), '波动率 · 看过去 不可用 · 预测后 不可用');
  assert.equal(templateName('momentum', [{ id: 'momentum', name: '动量模板' }]), '动量模板', 'the list\'s own name first');
  assert.equal(templateName('my_template'), 'my_template');
  assert.equal(templateName(undefined), '不可用');
});

// --- in English --------------------------------------------------------------------------------
const CHINESE = /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/;
after(() => setLanguage('zh'));
const inEnglish = (run) => {
  setLanguage('en', { ...common, ...words });
  try { return run(); } finally { setLanguage('zh'); }
};

test('every Chinese text the calculation and the worker keep with a result has its English', () => {
  const dashboard = new URL('../../', import.meta.url);
  const research = readFileSync(new URL('backtesting/research/__init__.py', dashboard), 'utf8');
  const worker = readFileSync(new URL('core/lab_service.py', dashboard), 'utf8');
  const kept = [
    // The code of the calculation without its comments and docstrings: every Chinese text of it reaches the page.
    ...[...research.replace(/"""[\s\S]*?"""/g, '').replace(/#.*$/gm, '').matchAll(/f?"([^"\n]*[\u4e00-\u9fff][^"\n]*)"/g)].map((match) => match[1]),
    ...[...worker.matchAll(/setdefault\("warnings", \[\]\)\.(?:insert\(0, |append\()"([^"]+)"/g)].map((match) => match[1]),
  ].map((text) => text.replace(/\{len\([^}]*\)\}/g, '5').replace(/\{[^}]*\}/g, '3'));
  assert.ok(kept.length >= 12, `the texts were read from the code: ${kept.length}`);
  for (const text of kept) {
    assert.equal(ownText(text), text, 'unchanged in Chinese');
    assert.doesNotMatch(inEnglish(() => ownText(text)), CHINESE, text);
  }
  assert.equal(inEnglish(() => ownText('一个人写的话')), '一个人写的话');
  assert.equal(inEnglish(() => ownText('5 只股票里有 3 只的验证误差优于基线，各只表现不一致。')).match(/\d+/g).sort().join(), '3,5');
});

test('a question the form filled in follows the language and the method; a typed one stays', () => {
  const chinese = questionOf('momentum');
  assert.equal(shownQuestion(chinese), chinese);
  assert.equal(keptQuestion(chinese), chinese);
  inEnglish(() => {
    const shown = questionOf('momentum');
    assert.doesNotMatch(shown, CHINESE);
    assert.equal(shownQuestion(chinese), shown);
    assert.equal(keptQuestion(shown), chinese, 'the draft keeps the Chinese, so it opens in either language');
    assert.equal(questionFor(shown, 'volatility'), questionOf('volatility'));
    assert.equal(questionFor(chinese, 'volatility'), questionOf('volatility'));
    for (const typed of ['A question of mine', '我自己的问题']) {
      assert.equal(shownQuestion(typed), typed);
      assert.equal(keptQuestion(typed), typed);
      assert.equal(questionFor(typed, 'volatility'), typed);
    }
  });
});

test('the conclusion goes the same way in English, and says as much', () => {
  const english = (part) => inEnglish(() => say(part).text);
  assert.match(english({}), /6\.4% better than simply guessing the average/);
  assert.match(english({ improvement: -3.34 }), /3\.3% worse than simply guessing the average/);
  assert.match(english({ improvement: 0 }), /about as well as/);
  for (const improvement of [null, NaN]) assert.doesNotMatch(english({ improvement }), /better|worse/);
  for (const improvement of [6, 1.2, 0, -5, null]) for (const synthetic of [false, true]) for (const samples of [900, 60]) for (const validationImprovement of [3, -1]) {
    const text = english({ improvement, synthetic, samples, validationImprovement });
    assert.doesNotMatch(text, CHINESE);
    assert.doesNotMatch(text, /  |[.,;:][A-Za-z]|undefined|null|NaN/, text);
    assert.equal(/synthetic demo data/.test(text), synthetic, text);
  }
});
