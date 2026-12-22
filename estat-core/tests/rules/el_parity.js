// Umumiy test to'plami (fixtures.json) - JS tomoni: eski estat_logic.js (EL v1.2) bilan.
// Python bilan bir xil natija berishi shart, faqat `js: "differs"` deb belgilangan (kelishilgan) farqlar bundan mustasno.
//
//   node tests/rules/el_parity.js <stat_backend>/static/js/estat_logic.js
const path = require('path');
const fs = require('fs');

const elPath = process.argv[2];
if (!elPath) { console.error('estat_logic.js yo\'lini bering'); process.exit(2); }
const EL = require(path.resolve(elPath));
EL.strict = true;
const { cases } = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures.json'), 'utf8'));

function setup(data) {
  // Har test uchun yangi manbalar; JS'da qiymatlar matn (eski data_report), shuning uchun String() qilinadi
  const sources = {};
  for (const name of Object.keys(data)) {
    const items = data[name].map(it => {
      const o = {};
      for (const k of Object.keys(it)) o[k] = it[k] == null ? '' : String(it[k]);
      return o;
    });
    sources[name] = items;
    EL.use(name, EL.reportSource(items));
  }
  EL.refresh();
  return sources;
}

function violations(text) {
  if (!text) return 0;
  const m = /\(yana (\d+) ta\)\s*$/.exec(text);
  return m ? +m[1] + 1 : 1;
}

function run(c) {
  const sources = setup(c.data);
  if (c.kind === 'check') return violations(EL.check(c.spec)());
  if (c.kind === 'calc') {
    EL.calc(Object.assign({ lock: false }, c.spec))();
    const out = {};
    for (const key of Object.keys(c.expect.values)) {
      const row = sources.cur.find(r => String(r.row) === key);
      out[key] = {};
      for (const col of Object.keys(c.expect.values[key])) {
        const v = row ? row[col] : undefined;
        out[key][col] = v === '' || v === undefined ? null : Number(v);
      }
    }
    return out;
  }
  const v = EL._internal.ev(c.term, {});
  return Number.isNaN(v) ? null : v;
}

function expected(c) {
  return c.kind === 'check' ? c.expect.violations : c.kind === 'calc' ? c.expect.values : c.expect.value;
}

function same(a, b) {
  if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b));
  if (a && b && typeof a === 'object') return JSON.stringify(Object.keys(a)) === JSON.stringify(Object.keys(b)) && Object.keys(a).every(k => same(a[k], b[k]));
  return a === b;
}

let ok = 0, bad = 0, differs = 0;
for (const c of cases) {
  let got;
  try { got = run(c); } catch (e) { got = 'ERROR: ' + e.message; }
  const match = same(got, expected(c));
  if (c.js === 'differs') {
    differs++;
    console.log(`${match ? 'UNEXPECTED-SAME' : 'DIFFERS (kutilgan)'} ${c.name}  js=${JSON.stringify(got)}`);
    if (match) bad++;
    continue;
  }
  if (match) ok++; else bad++;
  console.log(`${match ? 'OK  ' : 'FAIL'} ${c.name}${match ? '' : `  got=${JSON.stringify(got)} want=${JSON.stringify(expected(c))}`}`);
}
console.log(`\n${ok} OK, ${bad} FAIL, ${differs} kelishilgan farq`);
process.exit(bad ? 1 : 0);
