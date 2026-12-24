// Module hooks that let a node test draw a component from src/ with react-dom/server: `.tsx` is compiled with the
// TypeScript the build uses, everything else (`@/`, extensionless imports) is as in tsxHooks.mjs. A test registers them with
//   register('./renderHooks.mjs', import.meta.url)
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { resolve } from './tsxHooks.mjs';

export { resolve };

export async function load(url, context, nextLoad) {
  if (!url.endsWith('.tsx')) return nextLoad(url, context);
  const { outputText } = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
  });
  return { format: 'module', source: `import.meta.env ??= { DEV: true, PROD: false, MODE: 'test' };\n${outputText}`, shortCircuit: true };
}
