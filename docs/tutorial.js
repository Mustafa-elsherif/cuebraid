'use strict';
const byId = id => document.getElementById(id);
const selected = new Set();
let pages, page, diff;
function node(tag, text, cls = '') {
  const elem = document.createElement(tag);
  elem.textContent = text;
  elem.className = cls;
  return elem;
}
function save(name, data) {
  const url = URL.createObjectURL(new Blob([data], {type:'text/plain;charset=utf-8'}));
  const a = node('a','');
  a.download = name;
  a.href = url;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function show(item, focus = false) {
  const info = byId('info');
  const list = byId('list');
  list.replaceChildren();
  for (const f of page.findings) {
    const button = node('button', 'L' + f.line + ' · ' + f.kind);
    if (selected.has(f.id)) button.append(node('span','Added'));
    if (f === item) button.setAttribute('aria-current','true');
    button.onclick = () => show(f, true);
    list.append(button);
  }
  info.replaceChildren(node('small', 'Line ' + item.line + ' / ' + item.kind),
    node('h2', item.issue), node('pre', item.snippet));
  if (item.verified) {
    if (item.before !== item.snippet) info.append(node('small','Adjacent element'), node('pre', item.before));
    info.append(node('small','Proposed change'), node('pre',item.after,'add'));
  } else {
    info.append(node('small','Manual review'));
  }
  info.append(node('p',item.reason));
  const details = node('details','');
  details.append(node('summary','Source guidance'));
  for (const hit of item.evidence) {
    const a = node('a',hit.title);
    a.href = hit.url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    details.append(a, node('p',hit.text));
  }
  info.append(details);
  if (item.verified) {
    const included = selected.has(item.id);
    const toggle = node('button',included ? 'Remove from patch' : 'Add to patch', 'primary');
    toggle.id = 'toggle';
    toggle.onclick = () => {
      if (included) selected.delete(item.id);
      else selected.add(item.id);
      show(item);
      byId('toggle').focus();
    };
    info.append(toggle);
  }
  const ids = page.findings.filter(f => selected.has(f.id)).map(f => f.id);
  diff = page.patches[ids.join(',')];
  byId('count').textContent = 'Patch · ' + ids.length + ' selected';
  byId('download').disabled = !diff;
  byId('diff').textContent = diff || 'Add a change to see its unified diff.';
  if (focus) info.focus();
}
function load() {
  page = pages[Number(byId('file').value)];
  selected.clear();
  show(page.findings[0]);
}
fetch('tutorial.json').then(res => res.json()).then(data => {
  pages = data;
  byId('file').onchange = load;
  byId('original').onclick = () => save(page.name, page.html);
  byId('download').onclick = () => save(page.name + '.patch', diff);
  load();
  byId('studio').hidden = false;
  byId('status').hidden = true;
}).catch(() => {
  byId('status').textContent = 'Examples unavailable. Reload this page over HTTPS or use the local application.';
});
