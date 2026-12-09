/* 助剂检索验收：对照《查询页面开发说明》第 7 节的 S01–S09。
 *
 * 用法：
 *   python tools/export_payload.py          # 生成 var/payload.json
 *   node tools/check_search.js var/payload.json
 */

'use strict';

const fs = require('fs');
const path = require('path');
const core = require(path.join(__dirname, '..', 'static', 'additives-core.js'));

const payloadPath = process.argv[2] || 'var/payload.json';
const data = core.buildIndex(JSON.parse(fs.readFileSync(payloadPath, 'utf8')));

let failures = 0;

function search(q, cat) {
  const out = core.search(data, { q: q, cat: cat || 'all' });
  return { results: out.results, partial: out.partial, ids: out.results.map((r) => r.item.id) };
}

function check(label, condition, detail) {
  if (condition) {
    console.log(`  ok   ${label}`);
  } else {
    failures += 1;
    console.log(`  FAIL ${label}${detail ? ' → ' + detail : ''}`);
  }
}

function firstIs(label, q, id) {
  const out = search(q);
  check(label, out.ids[0] === id, `首位=${out.ids[0] || '(空)'}，期望=${id}`);
  return out;
}

console.log('S01 牌号等价写法');
['DL-411', 'dl411', 'ＤＬ ４１１'].forEach((q) => firstIs(`"${q}" → 偶联剂`, q, 'coupling'));

console.log('S02 EBS 多用途');
const ebs = search('EBS');
['lubricant', 'mold_release', 'dispersant'].forEach((id, index) => {
  check(`EBS 第 ${index + 1} 位是 ${id}`, ebs.ids[index] === id, ebs.ids.slice(0, 3).join(','));
});
check('EBS 每个条目只出现一次', new Set(ebs.ids).size === ebs.ids.length);

console.log('S03 主/辅抗氧剂');
firstIs('"1010" → 主抗氧剂', '1010', 'primary_ao');
firstIs('"168" → 辅助抗氧剂', '168', 'secondary_ao');

console.log('S04 短缩写不串号');
firstIs('"OB" → 荧光增白剂', 'OB', 'oba');
firstIs('"OB-1" → 荧光增白剂', 'OB-1', 'oba');
firstIs('"OBSH" → 发泡剂', 'OBSH', 'foaming');

console.log('S05 现场问题');
firstIs('"袋口打不开" → 开口剂', '袋口打不开', 'antiblock');
firstIs('"走膜发涩" → 爽滑剂', '走膜发涩', 'slip');
firstIs('"薄膜内壁结水滴" → 防雾剂', '薄膜内壁结水滴', 'antifog');

console.log('S06 材料 + 问题');
firstIs('"PP 多次挤出 流动越来越快" → 辅助抗氧剂', 'PP 多次挤出 流动越来越快', 'secondary_ao');

console.log('S07 别名与颜料索引号');
firstIs('"相溶剂" → 相容剂', '相溶剂', 'compatibilizer');
firstIs('"流滴剂" → 防雾剂', '流滴剂', 'antifog');
firstIs('"PB15:3" → 着色剂', 'PB15:3', 'colorant');

console.log('S08 未收录牌号');
const missing = search('DL447');
check('"DL447" 无精确结果', missing.results.length === 0, `命中 ${missing.results.length} 项`);

console.log('S09 分类内检索');
const inCategory = search('UVA', 'processing');
check('加工成型类内搜 UVA 无结果', inCategory.results.length === 0);
const allCategory = search('UVA', 'all');
check('切回全部后能定位紫外线吸收剂', allCategory.ids[0] === 'uva', allCategory.ids.slice(0, 2).join(','));

console.log('S10 硅酮母粒/硅酮粉');
const silicone = search('硅酮母粒');
check(
  '"硅酮母粒" 同时命中润滑剂与脱模剂',
  silicone.ids.slice(0, 2).join(',') === 'lubricant,mold_release',
  silicone.ids.slice(0, 3).join(',')
);
check(
  '"硅酮粉" 同样命中两项',
  search('硅酮粉').ids.slice(0, 2).join(',') === 'lubricant,mold_release',
  search('硅酮粉').ids.slice(0, 3).join(',')
);

console.log('R01 结构');
check('条目数 21', data.items.length === 21, String(data.items.length));
check(
  '分类计数 4/4/5/8',
  data.categories.map((c) => c.count).join('/') === '4/4/5/8',
  data.categories.map((c) => c.count).join('/')
);
check('参考资料功能已移除', !('references' in data), 'payload 仍含 references');

if (failures) {
  console.error(`\n${failures} 项未通过`);
  process.exit(1);
}
console.log('\n全部通过');
