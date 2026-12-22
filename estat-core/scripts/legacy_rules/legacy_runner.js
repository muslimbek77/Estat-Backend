// Eski logic_*.js funksiyalarini soxta DOM bilan bajaradi (differensial test).
// node legacy_runner.js <cases.json> <legacy_results.json>
'use strict';
const fs = require('fs');
const vm = require('vm');

const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const { dom, files } = input;
const readline = require('readline');

function buildDom(sectionCode, rowsData) {
  const layout = dom[sectionCode] || [];
  const byRow = {};
  for (const r of rowsData || []) byRow[r.row] = r;
  const trs = [];
  const inputs = [];
  for (const row of layout) {
    const tr = { children: [] };
    tr.children.push({ parentElement: tr, children: [] });           // satr raqami katagi
    for (const cell of row.cells) {
      const td = { parentElement: tr, children: [] };
      if (cell.col) {
        const data = byRow[row.code] || {};
        let v = data[cell.col];
        if (v === undefined || v === null) v = '';
        const inp = {
          value: String(v), parentElement: td, disabled: false, columnId: cell.col,
          getAttribute: (a) => (a === 'type' ? 'number' : (a === 'data-column_id' ? cell.col : null)),
          closest: () => tr, classList: { add() {}, remove() {}, contains: () => false },
        };
        td.children.push(inp);
        td.firstElementChild = inp;
        inputs.push(inp);
      }
      tr.children.push(td);
    }
    tr.querySelectorAll = () => tr.children.flatMap((td) => td.children);
    trs.push(tr);
  }
  return { trs, inputs };
}

function makeDocument(built) {
  return {
    querySelectorAll(sel) {
      const m = /data-column_id=["'`]?(g\d+)/.exec(sel || '');
      if (m) return built ? built.inputs.filter((i) => i.columnId === m[1]) : [];
      return [];
    },
    querySelector(sel) {
      const m = /data-index=["'`]?(\d+):(\d+)/.exec(sel || '');
      if (m && built) {
        const tr = built.trs[+m[1]];
        const td = tr && tr.children[+m[2]];
        return td && td.children[0] ? td.children[0] : { value: '' };
      }
      return null;
    },
    getElementById: () => ({ textContent: '', innerHTML: '', classList: { add() {}, remove() {} } }),
  };
}

function makeJq(c) {
  const vals = {
    '#year': '2025', '#period_id': '17', '#organization_oked': c.org.oked, '#organization_soato': c.org.soato,
    '#organization_inn': c.org.inn, '#organization_okpo': c.org.okpo, '#user_type': 'organization',
  };
  return (sel) => ({ val: () => (sel in vals ? vals[sel] : ''), text: () => '', length: 1 });
}

const contexts = {};
function contextFor(file) {
  if (contexts[file]) return contexts[file];
  const ctx = vm.createContext({
    console: { log() {}, error() {}, warn() {} }, Math, parseFloat, parseInt, isNaN, Number, String, Array, JSON,
    Object, Set, Map, language: 'uz', lang: () => 'uz', window: {},
  });
  ctx.window = ctx;
  let err = null;
  try {
    vm.runInContext(files[file].functions, ctx, { timeout: 5000 });
  } catch (e) {
    err = String(e && e.message || e);
  }
  contexts[file] = { ctx, err };
  return contexts[file];
}

function runCase(c) {
  const { ctx, err } = contextFor(c.file);
  if (err) return { err: 'prelude: ' + err };
  const domSection = c.dom_section;
  const built = domSection ? buildDom(domSection, c.data['cur|' + domSection]) : null;
  ctx.document = makeDocument(built);
  ctx.$ = makeJq(c);
  // bo'lim o'zgaruvchilari
  for (const [name, ref] of Object.entries(files[c.file].refs)) {
    const key = (ref.src || 'cur') + '|' + (ref.src && ref.src !== 'prev_year' ? '' : ref.s);
    ctx[name] = c.data[key] !== undefined ? c.data[key] : [];
  }
  try {
    for (const k of files[c.file].constants) vm.runInContext(k, ctx, { timeout: 2000 });
    const r = vm.runInContext('(' + c.call + ')', ctx, { timeout: 2000 });
    if (c.target) {
      const layout = dom[domSection] || [];
      const ri = layout.findIndex((row) => row.code === c.target.r);
      if (ri < 0) return { err: 'target satr yoq' };
      const tr = built.trs[ri];
      const ci = layout[ri].cells.findIndex((cell) => cell.col === c.target.c);
      return { calc: tr.children[ci + 1].children[0].value };
    }
    return typeof r === 'string' ? r : (r ? String(r) : '');
  } catch (e) {
    return { err: String(e && e.message || e).slice(0, 200) };
  }
}

(async () => {
  const out = fs.createWriteStream(process.argv[3], { encoding: 'utf8' });
  const rl = readline.createInterface({ input: fs.createReadStream(process.argv[2].replace(/\.json$/, '.jsonl')) });
  let n = 0, errors = 0;
  for await (const line of rl) {
    if (!line.trim()) continue;
    const r = runCase(JSON.parse(line));
    if (r && r.err) errors++;
    n++;
    out.write(JSON.stringify(r) + '\n');
  }
  out.end();
  console.log('legacy results:', n, 'errors:', errors);
})();
