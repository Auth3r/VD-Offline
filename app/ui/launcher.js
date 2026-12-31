'use strict';
const $ = id => document.getElementById(id);
const all = selector => Array.from(document.querySelectorAll(selector));
const bridge = window.chrome?.webview;
const post = (action, value) => bridge?.postMessage({action, value});
let state, busy = true, stage = 'idle', timer, lines = 0;
const icons = {game: '\uE7FC', ini: '\uE9F9', save: '\uE74E', python: '\uE756', ports: '\uE968', engine: '\uE950'};
const note = (message, error = false) => {
  clearTimeout(timer);
  $('notice').textContent = message;
  $('notice').classList.toggle('error', error);
  $('notice').hidden = false;
  timer = setTimeout(() => $('notice').hidden = true, error ? 7900 : 4200);
};
function page(name) {
  for (const section of all('main > section')) section.hidden = section.id !== name;
  for (const button of all('nav button')) {
    if (button.dataset.page === name) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  document.querySelector('main').scrollTop = 0;
  if (name === 'logs' && $('follow').checked) $('stream').scrollTop = $('stream').scrollHeight;
}
function element(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function fix(key) {
  if (busy) return;
  switch (key) {
    case 'game': post('browse'); break;
    case 'ini': if (state.canPatch) post('patch'); else if (!state.ini) post('browse'); else note('请先退出游戏。'); break;
    case 'save': page('saves'); break;
    case 'ports': note('请关闭占用 27080 或 27081 的进程，再重新检查。'); break;
    case 'python': page('settings'); note('请在 runtime\\python 放置便携版，或安装带 SQLite 的 Python 3.10+ 及 cryptography 41+。'); break;
    case 'engine': note('请放置 VDGameRunner.exe，或安装 x64 CDB 并保留项目启动脚本。'); break;
  }
}
function renderChecks() {
  $('checks').replaceChildren();
  for (const item of state.checks) {
    const el = element(item.ok ? 'div' : 'button', undefined, 'check' + (item.ok ? '' : ' issue lock'));
    const names = element('div');
    names.append(element('strong', item.title), element('span', item.detail));
    el.append(element('i', icons[item.key]), names, element('i', item.ok ? '\uE73E' : '\uE783', 'mark'));
    el.title = item.key === 'ini' && state.ini ? item.detail + '\n' + state.ini : item.detail;
    if (!item.ok) el.onclick = () => fix(item.key);
    $('checks').append(el);
  }
}
function fileCell(file, empty) {
  if (empty) return element('td', '待初始化');
  if (!file) return element('td', '缺失', 'missing');
  const size = file.size > 1048575 ? (file.size / 1048576).toFixed(2) + ' MB' :
    file.size > 1023 ? (file.size / 1024).toFixed(1) + ' KB' : file.size + ' B';
  const cell = element('td', size);
  cell.append(element('small', file.modified));
  return cell;
}
function renderProfiles() {
  $('profiles').replaceChildren();
  $('empty').hidden = state.profiles.length > 0;
  for (const profile of state.profiles) {
    const current = profile.name.toLowerCase() === state.options.profile.toLowerCase();
    const row = element('tr'), title = element('td'), actions = element('td');
    title.append(element('strong', profile.name));
    if (current) title.append(element('span', '当前', 'chosen'));
    if (!profile.usable) {
      const warning = element('small', profile.empty ? '首次启动时初始化' : '文件不完整', 'missing');
      warning.title = profile.detail;
      title.append(warning);
    }
    const open = element('button', '打开目录', 'quiet lock');
    open.onclick = () => post('folder', profile.name);
    actions.append(open);
    if (!current) {
      const use = element('button', '切换', 'lock');
      use.onclick = () => post('select', profile.name);
      actions.append(use);
    }
    row.append(title, fileCell(profile.characters, profile.empty), fileCell(profile.events, profile.empty), actions);
    $('profiles').append(row);
  }
}
function showUpdate({message, percent, error}) {
  const determinate = !error && Number.isFinite(percent) && percent >= 0 && percent <= 100;
  for (const box of all('.updateStatus')) {
    const detail = box.querySelector('span'), bar = box.querySelector('progress'), label = box.querySelector('b');
    box.hidden = !message && !determinate;
    box.classList.toggle('error', error);
    if (detail.textContent !== message) {
      detail.textContent = message;
      detail.scrollTop = 0;
    }
    bar.hidden = label.hidden = !determinate;
    if (determinate) {
      bar.value = percent;
      label.textContent = Math.round(percent) + '%';
    }
  }
}
function phase() {
  const active = stage !== 'idle';
  const ready = state?.ready;
  const issue = state?.checks.filter(item => !item.ok).length;
  const label = {starting: '正在启动服务', playing: '本地服务运行中', stopping: '正在停止'};
  $('status').lastElementChild.textContent = active ? label[stage] :
    !state ? '正在检查' : ready ? '准备就绪' : issue + ' 项待处理';
  $('status').className = active ? 'active' : ready ? 'ready' : 'pending';
  $('footerInfo').textContent = active ? '127.0.0.1 · 27080 / 27081' : '本地服务未启动';
  const btn = $('launch');
  btn.classList.toggle('active', active);
  btn.querySelector('span').textContent = stage === 'stopping' ? '正在停止' : active ? '停止本局' :
    !state || busy ? '处理中…' : '开始游戏';
  btn.querySelector('i').textContent = active ? '\uE71A' : '\uE768';
  btn.disabled = stage === 'stopping' || (!active && (busy || !state));
  for (const el of all('.lock, #theme')) el.disabled = busy;
  for (const el of all('[data-act="browse"]')) el.disabled = busy || active;
  for (const el of all('.updateButton')) {
    el.disabled = !state || busy || active;
    el.title = active ? '请先结束本局再更新' : el.dataset.act === 'update' ?
      '从 Auth3r/VD-Offline 的公开发布版更新程序，保留存档、设置和备份' : '从本地文件更新程序';
  }
  if (state) {
    $('patch').disabled = busy || !state.canPatch || state.checks.find(c => c.key === 'ini').ok;
    $('restore').disabled = busy || !state.canRestore;
    $('resetImage').disabled = busy || !state.options.background;
    $('backup').disabled = busy || !state.profiles.some(p => p.usable && p.name.toLowerCase() === state.options.profile.toLowerCase());
  }
}
function render(s) {
  state = s;
  const o = s.options, light = o.theme === 'light';
  document.documentElement.dataset.theme = o.theme;
  $('theme').querySelector('i').textContent = light ? '\uE708' : '\uE706';
  $('themeText').textContent = $('theme').title = light ? '切换为深色' : '切换为浅色';
  $('gamePath').title = $('gamePath').value = o.game;
  $('chooseGame').title = o.game ? '当前游戏程序 · ' + o.game : '选择 Vindictus.exe';
  $('pythonPath').textContent = 'Python · ' + (s.python || '未找到可用的 python.exe');
  const config = s.checks.find(c => c.key === 'ini');
  $('endpoint').textContent = config.ok ? '已指向 127.0.0.1:27080' :
    !s.ini ? '请先选择游戏本体' : !s.canPatch ? '请先退出游戏' :
    s.iniExists === false ? '尚未创建' : '尚未指向本地服务';
  $('iniPath').textContent = s.ini || '请选择游戏目录下的 Vindictus\\Binaries\\Win64\\Vindictus.exe';
  $('patch').textContent = s.ini && s.iniExists === false ? '创建配置' : '一键修补';
  $('endpoint').title = s.ini;
  $('zoom').value = o.zoom;
  $('capture').checked = o.capture;
  $('version').textContent = s.version;
  $('profile').textContent = s.profiles.find(p => p.name.toLowerCase() === o.profile.toLowerCase())?.name || '选择存档';
  $('profile').title = $('profile').textContent;
  $('bgPath').textContent = s.custom ? o.background : '默认背景 · 库汉锻铁与篝火余烬';
  const image = $('custom');
  if (!s.custom) { image.hidden = true; image.removeAttribute('src'); delete image.dataset.file; }
  else if (image.dataset.file !== o.background) {
    image.dataset.file = o.background;
    image.onload = () => image.hidden = false;
    image.onerror = () => { image.hidden = true; note('背景图无法读取，已显示默认纹章。', true); };
    image.src = '/background?v=' + Date.now();
  }
  renderChecks();
  renderProfiles();
}
function pushLog(line) {
  const stream = $('stream');
  if (lines === 1000) { stream.firstChild.remove(); lines--; }
  stream.append(element('div', line));
  lines++;
  $('lineCount').textContent = lines + ' 行 · 最多保留最近 1000 行';
  if ($('follow').checked) stream.scrollTop = stream.scrollHeight;
}
bridge?.addEventListener('message', ({data}) => {
  switch (data.type) {
    case 'state': render(data); break;
    case 'phase': break;
    case 'update': showUpdate(data); return;
    case 'notice': note(data.message, data.error); return;
    case 'log': pushLog(data.line); return;
    case 'display':
      if (!$('language').querySelector('option[value="' + CSS.escape(data.value.language) + '"]'))
        $('language').add(new Option(data.value.language, data.value.language));
      for (const k of ['width', 'height', 'mode', 'language']) $(k).value = data.value[k];
      return;
    default: return;
  }
  busy = data.busy;
  stage = data.stage;
  phase();
});
for (const b of all('[data-page]')) b.onclick = () => page(b.dataset.page);
for (const b of all('[data-act]')) b.onclick = () => {
  if (b.classList.contains('updateButton')) {
    if (b.disabled) return;
    busy = true;
    phase();
  }
  post(b.dataset.act);
};
$('launch').onclick = () => {
  if (stage !== 'idle') return post('stop');
  const problem = state.checks.find(c => !c.ok);
  if (problem) {
    note(problem.title + ' · ' + problem.detail, true);
    $('checks').querySelector('.issue')?.focus();
  } else post('start');
};
$('zoom').onchange = () => post('zoom', $('zoom').value);
$('capture').onchange = () => post('capture', $('capture').checked);
$('display').onsubmit = e => {
  e.preventDefault();
  post('display', {width: $('width').valueAsNumber, height: $('height').valueAsNumber,
    mode: Number($('mode').value), language: $('language').value});
};
$('newSave').onclick = () => { $('newName').value = ''; $('newDialog').showModal(); $('newName').focus(); };
$('create').onsubmit = e => { e.preventDefault(); $('newDialog').close(); post('new', $('newName').value.trim()); };
$('cancel').onclick = () => $('newDialog').close();
$('copy').onclick = async () => {
  if (!lines) return note('暂无可复制的日志。');
  try { await navigator.clipboard.writeText($('stream').innerText); note('运行日志已复制。'); }
  catch {
    const selection = window.getSelection();
    selection.selectAllChildren($('stream'));
    const ok = document.execCommand('copy');
    if (ok) selection.removeAllRanges();
    note(ok ? '运行日志已复制。' : '已选中日志，请按 Ctrl+C 复制。');
  }
};
$('clear').onclick = () => { lines = 0; $('stream').replaceChildren(); $('lineCount').textContent = '0 行'; };
$('follow').onchange = () => { if ($('follow').checked) $('stream').scrollTop = $('stream').scrollHeight; };
if (bridge) post('ready');
else note('请通过 VD.Launcher.exe 打开启动器。', true);
