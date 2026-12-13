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
const modeNames = {review:'Structural review',ranked:'Offline ranking',local:'Local model',worker:'External worker'};
const info = {
  review:'Uses structural checks only. No language model runs. You decide whether a proposed name fits.',
  ranked:'A small trained classifier ranks existing text and can hold back weak suggestions. No network or language model required.',
  local:'The local model receives markup context and evidence. Check the proposed meaning before approval.',
  worker:'Developer mode. A separate inference worker must process the queue. Use only trusted workers with approved data.'
};
const active = new Set(['queued','running','waiting']);
const tokenKey = 'cuebraid-token';
const qs = new URLSearchParams(location.hash.slice(1));
let token = qs.get('token');
try { token ||= sessionStorage.getItem(tokenKey); } catch {}
if (qs.has('token')) history.replaceState(null,'',location.pathname);
let prefs = {mode:'review',pace:2000,wrap:true};
try {
  const saved = JSON.parse(localStorage.getItem('cuebraid-settings'));
  if (saved && ['auto',...Object.keys(modeNames)].includes(saved.mode)) prefs.mode = saved.mode;
  if (saved && [2000,5000,10000].includes(saved.pace)) prefs.pace = saved.pace;
  if (saved && typeof saved.wrap === 'boolean') prefs.wrap = saved.wrap;
} catch {}
let view, epoch = 0, timer, busy = false, run, current, model, importedSource = null;
let chosen = new Set(), savedRuns = [];
const selections = new Map();
const path = id => '/runs/' + encodeURIComponent(id);
const node = (tag,text='',css='') => {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = css;
  return el;
};
const date = iso => new Date(iso).toLocaleString('en-GB', {dateStyle:'medium', timeStyle:'short'});
const statusText = (value,quiet=false) => {
  $('status').classList.toggle('sr',quiet);
  $('status').textContent = value;
};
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
  try { sessionStorage.removeItem(tokenKey); } catch {}
  run = null;
  savedRuns = [];
  selections.clear();
  chosen.clear();
  $('filter').value = '';
  $('file').value = '';
  $('html').value = '';
  importedSource = null;
  $('filename').value = 'index.html';
  count();
  $('detail').querySelector('h1').textContent = '';
  $('message').textContent = '';
  for (const id of ['runs','items','inspection','events','content','summary','state','matches','model']) $(id).replaceChildren();
  $('confirm').close();
  show('login');
}
async function api(url,method='GET',body,raw=false) {
  const session = token;
  const headers = {Authorization:'Bearer ' + token};
  if (body) headers['Content-Type'] = 'application/json';
  const response = await fetch('/api/v1'+url,{
    method,headers,body:JSON.stringify(body),signal:AbortSignal.timeout(20000),redirect:'error'
  });
  if (token !== session) throw new Error('Session changed. Reopen the workspace.');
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
    statusText('');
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

function modes(keepSettings=false) {
  const mode = keepSettings ? $('defaultMode').value : prefs.mode;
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
  $('defaultMode').value = mode;
  $('mode').value = prefs.mode === 'auto' || (prefs.mode === 'local' && !model.ready) ? auto : prefs.mode;
  $('mode').onchange();
  if (!keepSettings) {
    $('pace').value = prefs.pace;
    $('wrap').checked = prefs.wrap;
  }
  document.body.classList.toggle('wrap-code', prefs.wrap);
}
$('mode').onchange = () => { $('explain').textContent = info[$('mode').value]; };
async function connect() {
  model = (await api('/runs')).model;
  try { sessionStorage.setItem(tokenKey,token); } catch {}
  modes();
  show('create');
}
$('login').onsubmit = e => {
  e.preventDefault();
  if (busy) return;
  token = $('secret').value.trim();
  $('secret').value = '';
  act(connect);
};
$('new').onclick = () => act(()=>show('create'));
$('settings').onclick = () => act(()=>{ modes(); show('preferences'); });
$('check').onclick = () => act(async()=>{
  model = (await api('/runs')).model;
  modes(true);
  statusText('Connection status updated.');
});
$('options').onsubmit = e => {
  e.preventDefault();
  act(()=>{
    prefs = {mode:$('defaultMode').value,pace:Number($('pace').value),wrap:$('wrap').checked};
    modes();
    try {
      localStorage.setItem('cuebraid-settings',JSON.stringify(prefs));
      statusText('Settings saved.');
    } catch {
      statusText('Browser storage is unavailable. Settings apply until you reload.');
    }
  });
};
$('logout').onclick = () => {
  if (busy) return;
  lock();
  location.replace(location.pathname);
};

function count() {
  const source = $('html').value;
  const n = source.split('\n').length;
  const exact = importedSource ?? source;
  $('chars').textContent = exact.length.toLocaleString('en-GB') + ' / 100,000 characters';
  const crlf = exact.includes('\r\n');
  $('format').textContent = 'UTF-8 · ' + (crlf ? (/(^|[^\r])\n/.test(exact) ? 'Mixed' : 'CRLF') : 'LF');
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
    $('html').setSelectionRange?.(0,0);
    $('html').scrollTop = $('html').scrollLeft = 0;
    $('numbers').scrollTop = 0;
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
  if (/\r(?!\n)|\0/.test(source)) throw new Error('Use UTF-8 HTML with LF or CRLF line endings and no null characters.');
  replace(file.name,source);
});
$('editor').onsubmit = e => {
  e.preventDefault();
  act(async()=>{
    const html = importedSource ?? $('html').value;
    if (!html.trim()) throw new Error('Paste some markup first.');
    if (!html.includes('<')) throw new Error('Include HTML tags in the source.');
    statusText('Saving the review…');
    const result = await api('/runs','POST',{html,name:$('filename').value,mode:$('mode').value});
    await openRun(result.id);
  });
};

async function historyView() {
  const data = await api('/runs');
  model = data.model;
  savedRuns = data.runs;
  if (view !== 'historyView') $('filter').value = '';
  filterHistory();
  show('historyView');
}
function filterHistory() {
  const term = $('filter').value.trim().toLowerCase();
  const matches = savedRuns.filter(item=>item.name.toLowerCase().includes(term));
  $('matches').textContent = matches.length+' of '+savedRuns.length+' reviews';
  const list = $('runs');
  list.replaceChildren();
  if (!savedRuns.length) list.append(node('p','No saved reviews yet. Choose New review to start with a sample or your own HTML.'));
  else if (!matches.length) list.append(node('p','No matches. Clear the filename filter to see all reviews.'));
  for (const item of matches) {
    const btn = node('button','','run');
    btn.append(node('b',item.name),node('span',modeNames[item.mode]),node('span',date(item.created)),node('span',item.status,'state'));
    btn.onclick = () => act(()=>openRun(item.id));
    list.append(btn);
  }
}
$('filter').oninput = filterHistory;
$('history').onclick = $('refresh').onclick = () => act(historyView);

function code(text,css='') {
  const pre = node('pre',text,'source '+css);
  pre.tabIndex = 0;
  return pre;
}
function comparison(f) {
  const after = code(f.after,'after');
  // Highlight only an exact insertion. Never parse source as DOM.
  const offset = f.after.length - f.before.length;
  if (offset > 0) {
    let i = 0;
    while (i < f.before.length && f.before[i] === f.after[i]) i++;
    if (f.before.slice(i) === f.after.slice(i + offset)) {
      after.replaceChildren(node('span',f.after.slice(0,i)),node('mark',f.after.slice(i,i+offset)),
        node('span',f.after.slice(i+offset)));
    }
  }
  return [node('h3','Before'),code(f.before,'before'),node('h3','Proposed change'),after];
}
function inspect(f) {
  current = f.id;
  const index = run.findings.indexOf(f);
  $('position').textContent = (index+1)+' of '+run.findings.length;
  $('prev').disabled = index === 0;
  $('next').disabled = index === run.findings.length-1;
  const card = $('inspection');
  card.setAttribute('aria-label',f.id+' · Line '+f.line+' · '+f.issue);
  card.replaceChildren(node('div',f.id+' · '+f.kind+' · Line '+f.line,'eyebrow'),node('h2',f.issue));
  if (f.snippet !== f.before) card.append(node('h3','Source element'),code(f.snippet));
  if (f.candidates.length) {
    const cues = node('dl','','cues');
    for (const value of f.candidates) {
      cues.append(node('dt',f.origins[value]),node('dd',value,value === f.proposal?'candidate':''));
    }
    card.append(node('h3','Author cues'),cues);
  }
  if (f.proposal && f.candidates.length > 1) card.append(node('h3','Candidate name'),node('p',f.proposal,'candidate'));
  if (!f.proposal && active.has(run.status)) card.append(node('p','Waiting for a decision…'));
  else if (!f.proposal && (run.status === 'review' || run.status === 'approved')) {
    card.append(node('h3','Needs manual review'),
      node('p','No name proposed. Inspect the rendered page to establish the intended meaning.'));
  }
  if (f.reason) card.append(node('p',f.reason));
  if (f.proposal && !f.verified && ['review','approved'].includes(run.status)) {
    card.append(node('p','This suggestion did not pass all checks. It cannot be included in the patch.'));
  }
  if (f.before && f.after) {
    const [oldTitle,before,newTitle,after] = comparison(f);
    oldTitle.className = 'old-heading';
    newTitle.className = 'new-heading';
    card.classList.toggle('comparison',true);
    card.append(oldTitle,before,newTitle,after);
  } else card.classList.toggle('comparison',false);
  const reviewHere = node('button','Review selection ('+chosen.size+')','primary review-here');
  reviewHere.hidden = !chosen.size;
  reviewHere.onclick = () => $('approve').click();
  if (run.status === 'review' && f.verified) {
    const select = node('button',chosen.has(f.id)?'Remove from selection':'Add to selection','select-change');
    select.onclick = () => {
      if (chosen.has(f.id)) chosen.delete(f.id);
      else chosen.add(f.id);
      select.textContent = chosen.has(f.id)?'Remove from selection':'Add to selection';
      renderItems(false);
      reviewHere.textContent = $('approve').textContent;
      reviewHere.hidden = !chosen.size;
      statusText(f.id+(chosen.has(f.id)?' added. ':' removed. ')+chosen.size+' selected.',true);
    };
    card.append(select);
  }
  if (run.status === 'review' && (f.verified || chosen.size)) card.append(reviewHere);
  if (run.status === 'approved') card.append(node('p',run.approved.includes(f.id)?'Included in the approved patch.':'Excluded from this patch.'));
  if (run.status === 'approved' && run.diff) {
    const details = node('details');
    details.append(node('summary','View approved patch'),code(run.diff));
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
function jump(index) {
  const f = run.findings[index];
  if (!f) return;
  inspect(f);
  renderItems(false);
  $('items').querySelector('[aria-current]')?.scrollIntoView({block:'nearest'});
  $('inspection').focus({preventScroll:true});
  $('reviewPane').scrollIntoView({block:'start'});
}
$('prev').onclick = () => jump(run.findings.findIndex(f=>f.id === current)-1);
$('next').onclick = () => jump(run.findings.findIndex(f=>f.id === current)+1);
function renderItems(refresh=true) {
  const list = $('items');
  const position = list.scrollTop;
  list.replaceChildren();
  for (const [index,f] of run.findings.entries()) {
    const selected = run.status === 'approved' ? run.approved.includes(f.id) : chosen.has(f.id);
    const status = selected ? (run.status === 'approved' ? 'Approved' : 'Selected') :
      active.has(run.status) ? 'Pending' : f.verified ? (run.status === 'approved'?'Excluded':'Proposed') :
      run.status === 'failed' || run.status === 'cancelled' ? 'Stopped' : 'Manual';
    const btn = node('button','','item');
    if (f.id === current) btn.setAttribute('aria-current','true');
    btn.append(node('span',f.id+' · '+f.kind),node('span',status,selected?'staged':''),node('b','Line '+f.line+' · '+(f.proposal || f.kind)));
    btn.onclick = () => jump(index);
    list.append(btn);
  }
  list.scrollTop = position;
  const f = run.findings.find(item=>item.id === current);
  if (refresh && f) inspect(f);
  $('approve').textContent = 'Review selection (' + chosen.size + ')';
  $('approve').disabled = !chosen.size;
}
function render() {
  const s = run.status;
  $('state').textContent = modeNames[run.mode]+' / '+(s === 'review' ? 'Ready' : s);
  $('detail').querySelector('h1').textContent = run.name;
  const n = run.findings.length;
  const allowed = run.findings.filter(f=>f.verified).length;
  const counts = [date(run.created), n+(n===1?' finding':' findings')];
  if (s === 'approved') counts.push(run.approved.length+' approved');
  if (s === 'review' && n) counts.push(allowed+' eligible', (n-allowed)+' manual');
  $('summary').textContent = counts.join(' · ');
  $('cancel').hidden = !active.has(s);
  $('retry').hidden = !['cancelled','failed'].includes(s);
  $('download').hidden = s !== 'approved';
  $('approve').hidden = s !== 'review' || !allowed;
  $('delete').hidden = active.has(s);
  $('message').textContent = run.error || (s === 'waiting'?'Waiting for an inference worker. Run python worker.py '+run.id+' in the studio directory to read pending tasks. History keeps this review.':'');
  $('message').hidden = !$('message').textContent;
  $('queue').hidden = !n;
  $('reviewPane').classList.toggle('wide',!n);
  $('pager').hidden = n < 2;
  if (n) {
    if (!run.findings.some(f=>f.id===current)) current = run.findings[0].id;
    renderItems();
  } else {
    $('inspection').setAttribute('aria-label','Review status');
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
  if (data.status !== 'review') selections.delete(id);
  chosen = selections.get(id) || new Set();
  if (data.status === 'review') selections.set(id,chosen);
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
        if (run.status === 'review') selections.set(id,chosen);
        render();
        statusText('Run '+run.status+' · '+run.events.length+' events',true);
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
  selections.delete(run.id);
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
