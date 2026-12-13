'use strict';

const $ = id => document.getElementById(id);
const icons = {
  new:'M12 4v16M4 12h16',history:'M3 5v5h5M3 10a9 9 0 1 1 1 7M12 7v5l4 2',
  settings:'M3 7h6m4 0h8M3 17h11m4 0h3M9 4h4v6H9zM14 14h4v6h-4z',
  upload:'M4 15v5h16v-5M12 15V3m-5 5 5-5 5 5',download:'M4 15v5h16v-5M12 3v12m-5-5 5 5 5-5',
  play:'M6 4v16l13-8z',retry:'M4 5v6h6M4 11a8 8 0 1 1 1 6',
  delete:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7'
};
for (const el of document.querySelectorAll('[data-icon]')) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path = document.createElementNS(svg.namespaceURI,'path');
  path.setAttribute('d',icons[el.dataset.icon]);
  for (const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',
      'stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':true})) {
    svg.setAttribute(k,v);
  }
  svg.append(path);
  el.prepend(svg);
}

const sample = `<!doctype html>
<html lang="en">
  <title>Account settings</title>
  <main>
    <h1>Account settings</h1>
    <label>Email address</label>
    <input type="email" id="email">
    <button data-tooltip="Save changes">
      <svg aria-hidden="true" viewBox="0 0 24 24">
        <path d="M4 12l5 5L20 6" fill="none" stroke="currentColor"/>
      </svg>
    </button>
    <a href="/cart" data-tooltip="View cart"></a>
    <img src="photo.jpg">
  </main>
</html>
`;
const views = ['login','create','historyView','preferences','detail'];
const modeNames = {review:'Structural review',local:'Local model',worker:'External worker'};
const info = {
  review:'Uses structural checks only. No language model runs. You decide whether a proposed name fits.',
  local:'The local model receives markup context and evidence. Check the proposed meaning before approval.',
  worker:'Developer mode. A separate inference worker must process the queue. Use only trusted workers with approved data.'
};
const active = new Set(['queued','running','waiting']);
const tokenKey = 'cuebraid-token';
const qs = new URLSearchParams(location.hash.slice(1));
let token = qs.get('token') || sessionStorage.getItem(tokenKey);
if (qs.has('token')) history.replaceState(null,'',location.pathname);
let prefs = {mode:'auto',pace:2000,wrap:true};
try { Object.assign(prefs, JSON.parse(localStorage.getItem('cuebraid-settings'))); } catch {}
let view, epoch = 0, timer, busy = false, run, current, model, importedSource = null;
const chosen = new Set();
const path = id => '/runs/' + encodeURIComponent(id);
const node = (tag,text='',css='') => {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = css;
  return el;
};
const date = iso => new Date(iso).toLocaleString();
const statusText = value => { $('status').textContent = value; };
function error(text) {
  $('notice').hidden = !text;
  $('notice').textContent = text;
}
function show(next, focus=true) {
  clearTimeout(timer);
  epoch++;
  view = next;
  error('');
  statusText('');
  for (const id of views) $(id).hidden = next !== id;
  for (const [id,page] of Object.entries({new:'create',history:'historyView',settings:'preferences'})) {
    $(id).hidden = next === 'login';
    if (next === page) $(id).setAttribute('aria-current','page');
    else $(id).removeAttribute('aria-current');
  }
  if (focus) {
    if (next === 'login') $('secret').focus();
    else $(next).querySelector('h1').focus();
  }
}
function lock() {
  token = null;
  sessionStorage.removeItem(tokenKey);
  run = null;
  chosen.clear();
  $('html').value = '';
  importedSource = null;
  $('filename').value = 'index.html';
  count();
  $('detail').querySelector('h1').textContent = '';
  $('message').textContent = '';
  for (const id of ['runs','items','inspection','events','content']) $(id).replaceChildren();
  $('confirm').close();
  show('login');
}
async function api(url,method='GET',body,raw=false) {
  const headers = {Authorization:'Bearer ' + token};
  if (body) headers['Content-Type'] = 'application/json';
  const response = await fetch('/api/v1'+url,{
    method,headers,body:JSON.stringify(body),signal:AbortSignal.timeout(20000),redirect:'error'
  });
  if (response.status === 401 || response.status === 403) {
    lock();
    throw new Error('Access denied. Check your server token.');
  }
  if (!response.ok) {
    const data = await response.json().catch(()=>({}));
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed (' + response.status + '). Check the input and try again.');
  }
  if (response.status === 204) return;
  return raw ? response.blob() : response.json();
}
async function act(fn) {
  if (busy) return;
  busy = true;
  error('');
  $('main').setAttribute('aria-busy','true');
  try { await fn(); }
  catch (e) {
    error(e instanceof TypeError || e.name === 'TimeoutError'
      ? 'Connection interrupted. Check the server and reopen History before resubmitting.' : e.message);
    $('notice').scrollIntoView({block:'nearest'});
  } finally {
    busy = false;
    $('main').removeAttribute('aria-busy');
  }
}
function ask(title, label, parts, fn) {
  $('dialogTitle').textContent = title;
  $('content').replaceChildren(...parts);
  $('accept').textContent = label;
  $('accept').onclick = () => { $('confirm').close(); act(fn); };
  $('confirm').showModal();
}
$('back').onclick = () => $('confirm').close();

function modes() {
  const auto = model.ready ? 'local' : 'review';
  for (const id of ['mode','defaultMode']) {
    const input = $(id);
    input.replaceChildren();
    if (id === 'defaultMode') input.add(new Option('Automatic','auto'));
    for (const [key,value] of Object.entries(modeNames)) {
      const option = new Option(value,key);
      if (key === 'local' && !model.ready) {
        option.textContent += ' · offline';
        option.disabled = id === 'mode';
      }
      input.add(option);
    }
  }
  $('model').textContent = model.name + (model.ready ? ' is available.' : ' is unavailable. Start your local inference server and check again.');
  $('defaultMode').value = prefs.mode;
  $('mode').value = prefs.mode === 'auto' || (prefs.mode === 'local' && !model.ready) ? auto : prefs.mode;
  $('mode').onchange();
  $('pace').value = prefs.pace;
  $('wrap').checked = prefs.wrap;
  document.body.classList.toggle('wrap-code', prefs.wrap);
}
$('mode').onchange = () => { $('explain').textContent = info[$('mode').value]; };
async function connect() {
  model = (await api('/runs')).model;
  sessionStorage.setItem(tokenKey,token);
  modes();
  show('create');
}
$('login').onsubmit = e => {
  e.preventDefault();
  token = $('secret').value.trim();
  $('secret').value = '';
  act(connect);
};
$('new').onclick = () => act(()=>show('create'));
$('settings').onclick = () => act(()=>{ modes(); show('preferences'); });
$('check').onclick = () => act(async()=>{
  model = (await api('/runs')).model;
  modes();
  statusText('Connection status updated.');
});
$('options').onsubmit = e => {
  e.preventDefault();
  act(()=>{
    prefs = {mode:$('defaultMode').value,pace:Number($('pace').value),wrap:$('wrap').checked};
    localStorage.setItem('cuebraid-settings',JSON.stringify(prefs));
    modes();
    statusText('Settings saved.');
  });
};
$('logout').onclick = () => {
  if (busy) return;
  sessionStorage.removeItem(tokenKey);
  location.replace(location.pathname);
};

function count() {
  const source = $('html').value;
  const n = source.split('\n').length;
  $('chars').textContent = source.length.toLocaleString() + ' / 100,000 characters';
  const numbers = $('numbers');
  if (numbers.dataset.lines !== String(n)) {
    numbers.textContent = Array.from({length:n},(_,i)=>i+1).join('\n');
    numbers.dataset.lines = n;
  }
  $('numbers').scrollTop = $('html').scrollTop;
}
$('html').oninput = () => { importedSource = null; count(); };
$('html').onscroll = () => { $('numbers').scrollTop = $('html').scrollTop; };
function replace(name,source) {
  const load = () => {
    $('filename').value = name;
    // A native textarea normalizes CRLF. Keep exact line endings until edited.
    importedSource = source;
    $('html').value = source;
    count();
    $('html').focus();
  };
  if ($('html').value.trim()) ask('Replace current draft?', 'Replace', [
    node('p','This discards the text in the editor. Saved reviews stay in History.')
  ], load);
  else load();
}
$('sample').onclick = () => act(()=>replace('account.html',sample));
$('import').onclick = () => { $('file').value = ''; $('file').click(); };
$('file').onchange = () => act(async()=>{
  const file = $('file').files[0];
  if (!file) return;
  if (file.size > 400000) throw new Error('Choose a file up to 100,000 characters.');
  let source;
  try { source = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer()); }
  catch { throw new Error('Unable to read this file. Check UTF-8 encoding.'); }
  if (source.length > 100000) throw new Error('Split the file into smaller fragments.');
  replace(file.name,source);
});
$('editor').onsubmit = e => {
  e.preventDefault();
  act(async()=>{
    const html = importedSource ?? $('html').value;
    if (!html.trim()) throw new Error('Paste some markup first.');
    const result = await api('/runs','POST',{html,name:$('filename').value,mode:$('mode').value});
    await openRun(result.id);
  });
};

async function historyView() {
  const data = await api('/runs');
  model = data.model;
  const list = $('runs');
  list.replaceChildren();
  if (!data.runs.length) list.append(node('p','No saved reviews yet. Choose New review to start with a sample or your own HTML.'));
  for (const item of data.runs) {
    const btn = node('button','','run');
    btn.append(node('b',item.name),node('span',modeNames[item.mode]),node('span',date(item.created)),node('span',item.status,'state'));
    btn.onclick = () => act(()=>openRun(item.id));
    list.append(btn);
  }
  show('historyView');
}
$('history').onclick = $('refresh').onclick = () => act(historyView);

function comparison(f) {
  return [node('h3','Before'),node('pre',f.before,'source before'),
          node('h3','Proposed change'),node('pre',f.after,'source after')];
}
function inspect(f) {
  current = f.id;
  const card = $('inspection');
  card.replaceChildren(node('div',f.id+' · '+f.kind+' · Line '+f.line,'eyebrow'),node('h2',f.issue),
    node('h3','Source element'), node('pre',f.snippet,'source'));
  if (f.candidates.length) card.append(node('p','Author cues · '+f.candidates.join(' · ')));
  card.append(node('h3',f.proposal ? 'Candidate name' : 'Needs manual review'),
    node('p',f.proposal || 'No name proposed. Inspect the rendered page to establish the intended meaning.'));
  if (f.reason) card.append(node('p',f.reason));
  if (f.proposal && !f.verified && ['review','approved'].includes(run.status)) {
    card.append(node('p','This suggestion did not pass all checks. It cannot be included in the patch.'));
  }
  if (f.before && f.after) card.append(...comparison(f));
  if (run.status === 'review' && f.verified) {
    const select = node('button',chosen.has(f.id)?'Remove from selection':'Add to selection');
    select.onclick = () => {
      if (chosen.has(f.id)) chosen.delete(f.id);
      else chosen.add(f.id);
      renderItems();
      $('inspection').querySelector('button').focus();
    };
    card.append(select);
  }
  if (run.status === 'approved') card.append(node('p',run.approved.includes(f.id)?'Included in the approved patch.':'Excluded from this patch.'));
  if (run.status === 'approved' && run.diff) {
    const details = node('details');
    details.append(node('summary','View approved patch'),node('pre',run.diff,'source'));
    card.append(details);
  }
  if (f.evidence.length) card.append(node('h3','Source guidance'));
  for (const cite of f.evidence) {
    const details = node('details');
    details.append(node('summary',cite.id+' · '+cite.title),node('p',cite.text));
    if (cite.url.startsWith('https://www.w3.org/')) {
      const a = node('a','Read on W3C (opens a new tab)');
      a.href = cite.url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      details.append(a);
    }
    card.append(details);
  }
}
function renderItems() {
  const list = $('items');
  const position = list.scrollTop;
  list.replaceChildren();
  for (const f of run.findings) {
    const selected = run.status === 'approved' ? run.approved.includes(f.id) : chosen.has(f.id);
    const status = selected ? (run.status === 'approved' ? 'Approved' : 'Selected') :
      f.verified ? 'Proposed' : 'Manual';
    const btn = node('button','','item');
    if (f.id === current) btn.setAttribute('aria-current','true');
    btn.append(node('span',f.id+' · '+f.kind),node('span',status,selected?'staged':''),node('b','Line '+f.line+' · '+(f.proposal || f.kind)));
    btn.onclick = () => {
      list.querySelector('[aria-current]')?.removeAttribute('aria-current');
      btn.setAttribute('aria-current','true');
      inspect(f);
      $('inspection').tabIndex = -1;
      $('inspection').focus();
    };
    list.append(btn);
  }
  list.scrollTop = position;
  const f = run.findings.find(item=>item.id === current);
  if (f) inspect(f);
  $('approve').textContent = 'Review selection (' + chosen.size + ')';
  $('approve').disabled = !chosen.size;
}
function render() {
  const s = run.status;
  $('state').textContent = modeNames[run.mode]+' / '+s;
  $('detail').querySelector('h1').textContent = run.name;
  const n = run.findings.length;
  const allowed = run.findings.filter(f=>f.verified).length;
  $('summary').textContent = [date(run.created), modeNames[run.mode], n+' findings', s === 'approved' ?
    run.approved.length+' approved' : allowed+' eligible changes'].join(' · ');
  $('cancel').hidden = !active.has(s);
  $('retry').hidden = !['cancelled','failed'].includes(s);
  $('download').hidden = s !== 'approved';
  $('approve').hidden = s !== 'review' || !allowed;
  $('delete').hidden = active.has(s);
  $('message').textContent = run.error || (s === 'waiting'?'Waiting for an inference worker. Run python worker.py '+run.id+' in the studio directory to read pending tasks. History keeps this review.':'');
  $('message').hidden = !$('message').textContent;
  $('queue').hidden = !n;
  $('inspection').classList.toggle('wide',!n);
  if (n) {
    if (!run.findings.some(f=>f.id===current)) current = run.findings[0].id;
    renderItems();
  } else {
    const titles = {cancelled:'Review cancelled',failed:'Review stopped',review:'No findings in scope'};
    $('inspection').replaceChildren(node('h2',titles[s] || 'Review in progress'),
      node('p',s==='review'?'No supported naming issues surfaced. Test the rendered page and keyboard flow separately.':
        active.has(s)?'Activity updates automatically. Your draft is saved in this review.':'Retry the review or start a new one.'));
  }
  const list = $('events');
  const offset = list.scrollTop;
  list.replaceChildren();
  for (const event of run.events.slice().reverse()) {
    const li = node('li');
    li.append(node('b',event.agent+' · '+event.action),node('p',typeof event.detail==='string'?event.detail:JSON.stringify(event.detail)),node('span',date(event.time),'meta'));
    list.append(li);
  }
  if (!run.events.length) list.append(node('li','No events recorded.'));
  list.scrollTop = offset;
}
async function openRun(id) {
  const data = await api(path(id));
  show('detail',false);
  chosen.clear();
  current = null;
  run = data;
  render();
  $('detail').querySelector('h1').focus();
  if (active.has(run.status)) poll(epoch,id);
}
function poll(key,id) {
  timer = setTimeout(async()=>{
    if (epoch !== key) return;
    try {
      const data = await api(path(id));
      if (epoch !== key) return;
      error('');
      if (JSON.stringify(data)!==JSON.stringify(run)) {
        run = data;
        render();
        statusText('Run '+run.status+' · '+run.events.length+' events');
      }
      if (active.has(run.status)) poll(key,id);
    } catch {
      if (epoch === key) error('Updates stopped. Reopen this review from History to reconnect.');
    }
  }, prefs.pace);
}
async function action(name,body={}) {
  const id = run.id;
  await api(path(id)+'/'+name,'POST',body);
  await openRun(id);
}
$('cancel').onclick = () => act(()=>action('cancel'));
$('retry').onclick = () => act(()=>action('retry'));
$('delete').onclick = () => ask('Delete this review?', 'Delete review',[
  node('p','Remove '+run.name+' and its saved findings from History. This cannot be undone.')
], async()=>{
  await api(path(run.id),'DELETE');
  await historyView();
});
$('approve').onclick = () => {
  const ids = [...chosen];
  const parts = [node('p','Approval freezes this review. Only the changes below will be included in the downloadable patch. Check the wording and confirm that it matches each control’s purpose.')];
  for (const f of run.findings.filter(item=>chosen.has(item.id))) {
    parts.push(node('h3',f.id+' · Line '+f.line+' · '+f.proposal),...comparison(f));
  }
  ask('Approve '+ids.length+(ids.length===1?' change?':' changes?'), 'Approve selection',parts,()=>action('approve',{ids}));
};
$('download').onclick = () => act(async()=>{
  const blob = await api(path(run.id)+'/patch','GET',undefined,true);
  const a = node('a');
  a.href = URL.createObjectURL(blob);
  a.download = run.name+'.patch';
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),10000);
});
count();
if (token) {
  show('login',false);
  act(connect);
} else show('login');
