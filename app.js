/* 怪谈档案馆 前端逻辑 —— 无框架，纯原生 */
(function () {
  'use strict';
  const D = window.GUAI_DATA;
  const SERIES = ['大洛山系列', '槐坡村系列', '异常克星系列', '永夜诗系列', '南苗市系列'];
  const LS_KEY = 'guai_archive_v1';

  // ---------- 状态与持久化 ----------
  let user = load();
  function load() {
    try { return Object.assign({ notes: [], annos: {}, edits: {} }, JSON.parse(localStorage.getItem(LS_KEY) || '{}')); }
    catch (e) { return { notes: [], annos: {}, edits: {} }; }
  }
  function save() { localStorage.setItem(LS_KEY, JSON.stringify(user)); }
  function K(name) {
    const base = JSON.parse(JSON.stringify(D.knowledge[name] || []));
    const ed = user.edits[name] || {};
    base.forEach(x => { if (ed[x.id]) Object.assign(x, ed[x.id]); });
    (ed.__added || []).forEach(x => base.push(x));
    (ed.__deleted || []).forEach(id => { const i = base.findIndex(y => y.id === id); if (i >= 0) base.splice(i, 1); });
    return base;
  }
  function saveEdit(name, item) {
    user.edits[name] = user.edits[name] || {};
    user.edits[name][item.id] = Object.assign({}, user.edits[name][item.id], item);
    save();
  }
  function addItem(name, item) {
    user.edits[name] = user.edits[name] || {};
    user.edits[name].__added = user.edits[name].__added || [];
    user.edits[name].__added.push(item);
    save();
  }

  const $ = s => document.querySelector(s);
  const $$ = s => Array.from(document.querySelectorAll(s));
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // ---------- 轻量 Markdown 渲染 ----------
  // 编号列表：原文里每条编号之间常隔着空行，必须沿用原编号（<ol start>）并跨空行接续，
  // 否则每条都会被包进独立的 <ol>，渲染出来全是 1。
  const RE_OL = /^\s*(\d{1,3})\s*[\.．、](?!\d)\s*(.*)$/;
  const RE_UL = /^\s*[-*•]\s+(.*)$/;
  function md(src) {
    if (!src) return '';
    const lines = src.split('\n');
    let out = '', inOl = false, inUl = false, olLast = 0;
    const closeOl = () => { if (inOl) { out += '</ol>'; inOl = false; olLast = 0; } };
    const closeUl = () => { if (inUl) { out += '</ul>'; inUl = false; } };
    const closeLists = () => { closeOl(); closeUl(); };
    const openOl = n => { out += `<ol${n !== 1 ? ` start="${n}"` : ''}>`; inOl = true; olLast = n; };
    // 下一个非空行（用于判断空行是否只是同一列表项之间的间隔）
    const nextNonEmpty = i => {
      let j = i + 1;
      while (j < lines.length && lines[j].trim() === '') j++;
      return j < lines.length ? lines[j].replace(/\s+$/, '') : '';
    };
    const inline = t => esc(t)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    for (let i = 0; i < lines.length; i++) {
      let l = lines[i].replace(/\s+$/, '');
      const h = l.match(/^(#{1,3})\s+(.*)$/);
      if (h) { closeLists(); out += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`; continue; }
      if (/^\s*>\s?/.test(l)) { closeLists(); out += `<blockquote>${inline(l.replace(/^\s*>\s?/, ''))}</blockquote>`; continue; }
      const ol = l.match(RE_OL);
      if (ol) {
        const n = +ol[1];
        closeUl();
        if (!inOl) openOl(n);
        else if (n !== olLast + 1) { closeOl(); openOl(n); }
        else olLast = n;
        out += `<li>${inline(ol[2])}</li>`; continue;
      }
      const ul = l.match(RE_UL);
      if (ul) { closeOl(); if (!inUl) { out += '<ul>'; inUl = true; } out += `<li>${inline(ul[1])}</li>`; continue; }
      if (l.trim() === '') {
        const nx = nextNonEmpty(i);
        const nol = inOl && nx.match(RE_OL);
        const nul = inUl && !nol && nx.match(RE_UL);
        if (nol) { if (+nol[1] === olLast + 1) continue; }   // 同一列表：空行不打断
        if (nul) continue;                                    // 无序列表同理
        closeLists(); continue;
      }
      closeLists();
      out += `<p>${inline(l)}</p>`;
    }
    closeLists();
    return out;
  }

  // ---------- 章节目录 ----------
  const articles = D.articles;
  const byId = Object.fromEntries(articles.map(a => [a.id, a]));
  let currentId = null;
  let openSeries = { '大洛山系列': true, '槐坡村系列': false, '异常克星系列': false, '永夜诗系列': true, '南苗市系列': true };

  function renderChapters() {
    const filter = $('#seriesFilter').value;
    const box = $('#chapterList');
    box.innerHTML = '';
    for (const series of SERIES) {
      const arts = articles.filter(a => a.series === series && (filter === 'all' || filter === series));
      if (!arts.length) continue;
      const g = document.createElement('div'); g.className = 'series-group';
      const open = openSeries[series] || filter !== 'all';
      g.innerHTML = `<div class="series-title ${open ? 'open' : ''}">${series}<span class="series-count">${arts.length}</span></div>`;
      const list = document.createElement('div');
      list.style.display = open ? 'block' : 'none';
      arts.forEach(a => {
        const d = document.createElement('div');
        d.className = 'chapter' + (a.id === currentId ? ' active' : '');
        d.dataset.id = a.id;
        const m = a.title.match(/\(([^)]+)\)/);
        const no = m ? m[1] : '';
        const rest = a.title.replace(/\([^)]+\)/, '').replace(series, '').trim();
        d.innerHTML = `<span class="ch-no">${esc(no)}</span>${esc(rest)}`;
        d.onclick = () => openArticle(a.id);
        list.appendChild(d);
      });
      g.appendChild(list);
      g.querySelector('.series-title').onclick = () => {
        openSeries[series] = !openSeries[series];
        list.style.display = openSeries[series] ? 'block' : 'none';
        g.querySelector('.series-title').classList.toggle('open', openSeries[series]);
      };
      box.appendChild(g);
    }
  }

  function openArticle(id) {
    currentId = id;
    const a = byId[id];
    if (!a) return;
    $$('.chapter').forEach(c => c.classList.toggle('active', c.dataset.id === id));
    const el = $('#view-reader');
    el.innerHTML = `
      <div class="reader-wrap">
        <article class="reader-article">
          <h1 class="reader-title">${esc(a.title)}</h1>
          <div class="reader-meta">
            <span>系列：${esc(a.series)}</span><span>作者：八爪小喵</span>
            <span>约 ${esc(a.words)} 字</span>
            <a href="${esc(a.source)}" target="_blank" rel="noopener">查看原文 ↗</a>
          </div>
          <div class="reader-body">${md(a.body)}</div>
        </article>
        <div class="reader-side">
          <div class="side-card">
            <h4>本篇信息</h4>
            <div class="mini-label">文章 ID</div><div class="mini-value">${esc(a.id)}</div>
            <div class="mini-label">类型</div><div class="mini-value">${esc(a.type)}</div>
            <div class="mini-label">来源</div><div class="mini-value">B站专栏 · 大洛山怪谈宇宙合集</div>
          </div>
          <div class="side-card">
            <h4>我的批注</h4>
            <textarea id="annoInput" placeholder="记录对此章节的疑问、推测…" style="width:100%;min-height:70px;background:var(--bg);border:1px solid var(--line);color:var(--text);padding:8px;border-radius:5px;font-size:12px;outline:none"></textarea>
            <button class="btn primary" id="annoAdd" style="width:100%;margin-top:8px">添加批注</button>
            <div class="anno-list" id="annoList"></div>
          </div>
        </div>
      </div>`;
    $('#annoAdd').onclick = () => {
      const v = $('#annoInput').value.trim(); if (!v) return;
      user.annos[id] = user.annos[id] || [];
      user.annos[id].push({ text: v, time: Date.now() });
      save(); $('#annoInput').value = ''; renderAnnos(); toast('批注已保存');
    };
    renderAnnos();
    switchView('reader');
  }
  function renderAnnos() {
    const box = $('#annoList'); if (!box) return;
    const list = user.annos[currentId] || [];
    box.innerHTML = list.length ? list.map((n, i) =>
      `<div class="anno"><span class="del" data-i="${i}">✕</span>${esc(n.text)}<time>${new Date(n.time).toLocaleString('zh-CN')}</time></div>`
    ).join('') : '<div class="mini-label">暂无批注</div>';
    box.querySelectorAll('.del').forEach(b => b.onclick = () => {
      user.annos[currentId].splice(+b.dataset.i, 1); save(); renderAnnos();
    });
  }

  // ---------- 视图切换 ----------
  function switchView(v) {
    $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.view === v));
    $$('.view').forEach(s => s.classList.toggle('active', s.id === 'view-' + v));
    $('#sidebar').style.display = v === 'reader' ? 'flex' : 'none';
    if (v === 'reader' && !currentId) openArticle(articles[0].id);
    if (v === 'timeline') renderTimeline();
    if (v === 'stages') renderStages();
    if (v === 'abilities') renderAbilities();
    if (v === 'entities') renderEntities();
    if (v === 'clues') renderClues();
    if (v === 'rules') renderRules();
    if (v === 'analysis') renderAnalysis();
    if (v === 'notes') renderNotes();
    if (v === 'graph') renderGraph();
    if (v === 'search') renderSearch();
    $('#main').scrollTop = 0;
  }
  $$('.tab').forEach(t => t.onclick = () => switchView(t.dataset.view));
  $('#seriesFilter').onchange = renderChapters;

  // ---------- 主题切换（深色 / 浅色） ----------
  const THEME_KEY = 'guai_theme';
  function applyTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem(THEME_KEY, t); } catch (e) {}
    const b = $('#themeBtn');
    if (b) {
      b.textContent = t === 'light' ? '☾ 深色' : '☀ 浅色';
      b.title = t === 'light' ? '当前浅色主题，点击切换到深色' : '当前深色主题，点击切换到浅色';
    }
  }
  $('#themeBtn').onclick = () => applyTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
  applyTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark');

  // ---------- 通用小构件 ----------
  function srcTags(x) {
    return `<div class="tl-sources">${(x.sources || []).map(s => `<span class="tag" data-src="${esc(s)}">原文 ${esc(s)}</span>`).join('')}</div>`;
  }
  function editBtn(id) { return `<span class="mini-edit" data-edit="${esc(id)}">编辑</span>`; }
  function seriesRail(prefix, items) {
    const list = SERIES.filter(s => items.some(x => x.series === s));
    return `<nav class="series-rail">${list.map((s, i) => {
      const n = items.filter(x => x.series === s).length;
      return `<button data-target="${prefix}-${s}" class="${i === 0 ? 'active' : ''}">${s}<span>${n}</span></button>`;
    }).join('')}</nav>`;
  }
  function bindRail(el) {
    el.querySelectorAll('.series-rail button').forEach(b => b.onclick = () => {
      const t = document.getElementById(b.dataset.target);
      if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
      el.querySelectorAll('.series-rail button').forEach(x => x.classList.toggle('active', x === b));
    });
  }
  function sectionHead(series, title, subtitle, count) {
    return `<div class="section-head"><div><h3>${esc(title)}</h3><p>${esc(subtitle)}</p></div><span class="section-count">${count} 条</span></div>`;
  }

  // ---------- 时间线：三系列专属布局 ----------
  const PHASES = ['凌晨', '早上', '上午', '中午', '下午', '傍晚', '晚上', '深夜', '全天'];
  function enrichTimeline(list) {
    return list.map(t => {
      const o = Object.assign({}, t);
      const time = String(o.time);
      if (o.series === '大洛山系列') {
        if (o.anchor == null) {
          const m = time.match(/(\d+)\s*步/);
          o.anchor = m ? +m[1] : (time.includes('结局') ? 10002 : time.includes('异常后期') ? 10001 : time.includes('终点') ? 10000 : 0);
        }
      } else if (o.series === '槐坡村系列') {
        if (o.anchor == null) {
          const m = time.match(/第\s*(-?\d+)\s*日/);
          o.anchor = m ? +m[1] : 999;
        }
        o.phase = PHASES.find(p => time.includes(p)) || '全天';
      } else if (o.series === '永夜诗系列') {
        if (o.anchor == null) o.anchor = 0;
      } else if (o.anchor == null) {
        const map = { '第一挑战': 1, '第二挑战': 2, '第三挑战': 3, '最终节目': 4 };
        o.anchor = map[o.time] || 4;
      }
      return o;
    });
  }

  function renderTimeline() {
    const el = $('#view-timeline');
    const items = enrichTimeline(K('timeline'));
    let html = `<div class="view-head"><div><h2>时间线</h2><div class="sub">每个系列采用适合它的叙事结构：登山步道 / 日历日轴 / 关卡流程 / 三线并行</div></div></div>`;
    html += seriesRail('tl', items);

    // ===== 大洛山：步道线 + 幕后计划线 + 执勤记录线 =====
    const dl = items.filter(x => x.series === '大洛山系列');
    const dlTrail = dl.filter(x => (x.track || '步道') === '步道').sort((a, b) => a.anchor - b.anchor);
    const dlBehind = dl.filter(x => x.track === '幕后').sort((a, b) => a.anchor - b.anchor);
    const dlDuty = dl.filter(x => x.track === '执勤').sort((a, b) => a.anchor - b.anchor);
    html += `<section class="series-section" id="tl-大洛山系列">
      ${sectionHead('大洛山系列', '大洛山 · 登山步道', `步道线 ${dlTrail.length} 站 · 幕后计划 ${dlBehind.length} 条 · 执勤记录 ${dlDuty.length} 条`, dl.length)}
      <div class="trail">`;
    dlTrail.forEach(t => {
      const terminal = t.anchor === 10000 || String(t.time).includes('结局');
      const deep = t.anchor >= 6000 && t.anchor < 10000;
      html += `<div class="trail-stop ${terminal ? 'terminal' : deep ? 'deep' : ''}">
        <div class="trail-spine"><div class="trail-dot"></div><div class="trail-anchor">${esc(t.time)}</div></div>
        <div class="trail-card">
          <div class="card-head"><h4>${esc(t.title)}</h4>${editBtn(t.id)}</div>
          <p>${esc(t.desc)}</p>${srcTags(t)}
        </div>
      </div>`;
    });
    html += `</div>`;

    if (dlBehind.length) {
      const doneN = dlBehind.filter(x => x.done).length;
      html += `<div class="subsection">
        <div class="subsection-head"><h4>幕后计划线 · 某人的笔记</h4><span>18 项计划中已完成 ${doneN} 项</span></div>
        <div class="plan-grid">`;
      dlBehind.forEach(x => {
        const isRule = x.anchor >= 19;
        html += `<div class="plan-card ${x.done ? 'done' : ''} ${isRule ? 'wide' : ''}">
          <div class="plan-no">${isRule ? '规' : (x.done ? '✓' : '□')}</div>
          <div class="plan-body">
            <div class="plan-idx">${esc(x.time)}${editBtn(x.id)}</div>
            <h5>${esc(x.title)}</h5>
            <p>${esc(x.desc)}</p>${srcTags(x)}
          </div>
        </div>`;
      });
      html += `</div></div>`;
    }

    if (dlDuty.length) {
      html += `<div class="subsection">
        <div class="subsection-head"><h4>执勤方记录 · 通讯 / 音频 / 后记</h4><span>${dlDuty.length} 条</span></div>
        <div class="duty-list">`;
      dlDuty.forEach(x => {
        html += `<div class="duty-card">
          <div class="duty-time">${esc(x.time)}${editBtn(x.id)}</div>
          <h5>${esc(x.title)}</h5>
          <p>${esc(x.desc)}</p>${srcTags(x)}
        </div>`;
      });
      html += `</div></div>`;
    }
    html += `</section>`;

    // ===== 槐坡村：日历日轴 + 后续 =====
    const huai = items.filter(x => x.series === '槐坡村系列' && x.track !== '后续');
    const huaiAfter = items.filter(x => x.series === '槐坡村系列' && x.track === '后续');
    const dayMap = {};
    huai.forEach(t => { (dayMap[t.anchor] = dayMap[t.anchor] || []).push(t); });
    const days = Object.keys(dayMap).map(Number).sort((a, b) => a - b);
    const criticalDays = { 0: '大雾升起', 5: '镜子介入', 6: '山泉组覆灭', 7: '安国寺沦陷', 10: '真相广播' };
    html += `<section class="series-section" id="tl-槐坡村系列">
      ${sectionHead('槐坡村系列', '槐坡村 · 十日纪事', `第 -3 日 → 第 10 日，一日内按凌晨→深夜排列，共 ${huai.length} 个事件节点`, huai.length)}
      <div class="day-axis">`;
    days.forEach(d => {
      const evs = dayMap[d].sort((a, b) => PHASES.indexOf(a.phase) - PHASES.indexOf(b.phase));
      const crit = criticalDays[d];
      html += `<div class="day-group ${crit ? 'critical' : ''}">
        <div class="day-head"><div class="day-num">第 ${d} 日</div>${crit ? `<span class="day-flag">${crit}</span>` : ''}<div class="day-cnt">${evs.length} 条</div></div>
        <div class="day-events">`;
      evs.forEach(e => {
        html += `<div class="day-event">
          <div class="ev-phase">${esc(e.phase)}</div>
          <div class="ev-body"><div class="card-head"><h4>${esc(e.title)}</h4>${editBtn(e.id)}</div>
          <p>${esc(e.desc)}</p>${srcTags(e)}</div>
        </div>`;
      });
      html += `</div></div>`;
    });
    html += `</div>`;
    if (huaiAfter.length) {
      html += `<div class="subsection">
        <div class="subsection-head"><h4>后续 · 三仙篇与终章</h4><span>槐神篇之后的故事</span></div>
        <div class="duty-list">`;
      huaiAfter.forEach(x => {
        html += `<div class="duty-card">
          <div class="duty-time">${esc(x.time)}${editBtn(x.id)}</div>
          <h5>${esc(x.title)}</h5>
          <p>${esc(x.desc)}</p>${srcTags(x)}
        </div>`;
      });
      html += `</div></div>`;
    }
    html += `</section>`;

    // ===== 异常克星：阶段流程（每阶段多个事件） =====
    const yc = items.filter(x => x.series === '异常克星系列');
    const stages = [
      { a: 0, no: '00', name: '序幕 · 海选与入场', intro: '地铁怪谈 → 海报与招募 → 海选补位 → 《异常克星》开播', tag: '十位选手登场' },
      { a: 1, no: '01', name: '第一挑战 · 废弃海洋馆', intro: '被无效化的馬级异常 · 七大展区规则 · 元素之死 · 先知登顶', tag: '海洋馆篇' },
      { a: 2, no: '02', name: '第二挑战 · 雨林信仰之路', intro: '六座神坛与羽蛇信仰 · 空悬神位 · 道士夺冠却被禁言', tag: '雨林篇' },
      { a: 3, no: '03', name: '第三挑战 · 七峰寺索道', intro: '灵魂之海与深潜 · 赛克协会的人造神明 · 万有粒子二次觉醒', tag: '七峰寺篇' },
      { a: 4, no: 'FIN', name: '终章 · 后日谈与尾声', intro: '各选手结局 · 震小队与霆光 · 赛克协会的新实验「电子永生」', tag: '后日谈' },
    ].filter(st => yc.some(x => x.anchor === st.a));
    html += `<section class="series-section" id="tl-异常克星系列">
      ${sectionHead('异常克星系列', '异常克星 · 挑战流程', `从海选序幕到后日谈，共 ${stages.length} 个阶段、${yc.length} 个事件节点`, yc.length)}
      <div class="stage-list">`;
    stages.forEach(st => {
      const evs = yc.filter(x => x.anchor === st.a);
      html += `<div class="stage-block">
        <div class="stage-head"><span class="stage-no">${st.no}</span><div><div class="stage-name">${esc(st.name)}<span class="stage-tag">${esc(st.tag)}</span></div><div class="stage-intro">${esc(st.intro)}</div><div class="stage-cnt">${evs.length} 个事件节点</div></div><button class="stage-open-btn" data-stage-open="${st.a}">阶段档案 →</button></div>
        <div class="stage-events">`;
      evs.forEach(e => {
        html += `<div class="stage-event">
          <div class="card-head"><h4>${esc(e.title)}</h4>${editBtn(e.id)}</div>
          <div class="stage-time">${esc(e.time)}</div>
          <p>${esc(e.desc)}</p>${srcTags(e)}
        </div>`;
      });
      html += `</div></div>`;
    });
    html += `</div></section>`;

    // ===== 永夜诗：三线并行（外部线 / 晶灰市线 / 终局） =====
    const yy = items.filter(x => x.series === '永夜诗系列');
    const yyTracks = [
      { key: '外部', no: 'A', name: '外部线 · 诗与执勤局', intro: '《永夜叙事诗》在外部世界的档案 · 坎组与震小队穿门入城 · 安魂者的交易', tag: '外部世界' },
      { key: '晶灰市', no: 'B', name: '晶灰市线 · 城市与议会', intro: '长夜里的市民守则 · 日记与案件 · 议会、逃离计划与深潜导航厅', tag: '晶灰市' },
      { key: '终局', no: 'C', name: '终局 · 上浮与后日谈', intro: '主系统失控与「赞美灰光」· 论坛更新 · 露娜城的亡灵法术起源', tag: '终章与后日谈' },
    ].filter(tk => yy.some(x => (x.track || '外部') === tk.key));
    if (yy.length) {
      const cntOf = k => yy.filter(x => (x.track || '外部') === k).length;
      html += `<section class="series-section" id="tl-永夜诗系列">
        ${sectionHead('永夜诗系列', '永夜诗 · 三线并行', `外部线 ${cntOf('外部')} 条 · 晶灰市线 ${cntOf('晶灰市')} 条 · 终局 ${cntOf('终局')} 条`, yy.length)}
        <div class="stage-list">`;
      yyTracks.forEach(tk => {
        const evs = yy.filter(x => (x.track || '外部') === tk.key).sort((a, b) => a.anchor - b.anchor);
        html += `<div class="stage-block">
          <div class="stage-head"><span class="stage-no">${tk.no}</span><div><div class="stage-name">${esc(tk.name)}<span class="stage-tag">${esc(tk.tag)}</span></div><div class="stage-intro">${esc(tk.intro)}</div><div class="stage-cnt">${evs.length} 个事件节点</div></div></div>
          <div class="stage-events">`;
        evs.forEach(e => {
          html += `<div class="stage-event">
            <div class="card-head"><h4>${esc(e.title)}</h4>${editBtn(e.id)}</div>
            <div class="stage-time">${esc(e.time)}</div>
            <p>${esc(e.desc)}</p>${srcTags(e)}
          </div>`;
        });
        html += `</div></div>`;
      });
      html += `</div></section>`;
    }

    el.innerHTML = html;
    bindRail(el);
    bindSources(el);
    bindEdits(el, 'timeline', renderTimeline);
    el.querySelectorAll('[data-stage-open]').forEach(b => b.onclick = () => {
      stageCurrent = +b.dataset.stageOpen;
      switchView('stages');
    });
  }

  // ---------- 异常克星 · 阶段档案（场地经过 / 每人行动 / 异常规则） ----------
  let stageCurrent = 0;
  function renderStages() {
    const el = $('#view-stages');
    const profiles = D.knowledge.stageProfiles || [];
    if (!profiles.length) { el.innerHTML = '<div class="empty">暂无阶段档案</div>'; return; }
    if (stageCurrent < 0 || stageCurrent >= profiles.length) stageCurrent = 0;
    const p = profiles[stageCurrent];
    let html = `<div class="view-head"><div><h2>异常克星 · 阶段档案</h2><div class="sub">每个阶段：场地经过 → 每人行动 → 异常规则</div></div></div>`;
    html += `<div class="stage-tabs">${profiles.map((x, i) => `<button class="${i === stageCurrent ? 'active' : ''}" data-stage-i="${i}"><b>${esc(x.no)}</b><span class="st-name">${esc(x.name)}</span><span class="st-meta">${x.venues.length} 景 · ${x.cast.length} 人 · ${x.rules.length} 则</span></button>`).join('')}</div>`;
    html += `<div class="sp-head"><div class="sp-no">${esc(p.no)}</div><div><h3>${esc(p.name)}<span class="stage-tag">${esc(p.tag)}</span></h3><div class="sp-intro">${esc(p.intro)}</div></div></div>`;
    html += `<div class="sp-summary">${esc(p.summary)}</div>`;
    html += `<div class="sp-result"><b>阶段结果</b>${esc(p.result)}</div>`;
    const an = ((D.analysis && D.analysis.items) || []).find(a => a.stageNo === p.no);
    if (an) html += `<div class="sp-analysis-link"><button class="btn primary" data-an-jump="${esc(an.id)}">看这一关的整体分析：${esc(an.name)} →</button></div>`;

    html += `<h4 class="sp-section-title">场地经过<span>${p.venues.length} 处</span></h4><div class="venue-list">`;
    p.venues.forEach((v, i) => {
      html += `<div class="venue-card">
        <div class="venue-head"><span class="venue-idx">${String(i + 1).padStart(2, '0')}</span><h5>${esc(v.name)}</h5><span class="venue-role">${esc(v.role)}</span></div>
        <p class="venue-process">${esc(v.process)}</p>
        ${(v.rules && v.rules.length) ? `<div class="venue-rules"><span class="vr-label">规则</span><ul>${v.rules.map(r => `<li>${esc(r)}</li>`).join('')}</ul></div>` : ''}
      </div>`;
    });
    html += `</div>`;

    html += `<h4 class="sp-section-title">每人行动<span>${p.cast.length} 人</span></h4><div class="cast-grid">`;
    p.cast.forEach(c => {
      html += `<div class="cast-card"><div class="cast-head"><h5>${esc(c.name)}</h5><span class="cast-role">${esc(c.role)}</span></div><p>${esc(c.did)}</p></div>`;
    });
    html += `</div>`;

    html += `<h4 class="sp-section-title">异常规则<span>${p.rules.length} 条</span></h4><table class="rule-table sp-rules"><thead><tr><th style="width:22%">出处</th><th style="width:24%">规则原文</th><th>表层含义</th><th>隐藏含义 / 真实机制</th></tr></thead><tbody>`;
    p.rules.forEach(r => {
      html += `<tr><td>${esc(r.source)}</td><td class="rule-text">${esc(r.text)}</td><td>${esc(r.surface)}</td><td>${esc(r.hidden)}</td></tr>`;
    });
    html += `</tbody></table>`;

    html += `<div class="sp-nav">${stageCurrent > 0 ? `<button class="btn" data-stage-i="${stageCurrent - 1}">← ${esc(profiles[stageCurrent - 1].name)}</button>` : '<span></span>'}${stageCurrent < profiles.length - 1 ? `<button class="btn" data-stage-i="${stageCurrent + 1}">${esc(profiles[stageCurrent + 1].name)} →</button>` : ''}</div>`;

    el.innerHTML = html;
    el.querySelectorAll('[data-stage-i]').forEach(b => b.onclick = () => {
      stageCurrent = +b.dataset.stageI; renderStages(); $('#main').scrollTop = 0;
    });
    el.querySelectorAll('[data-an-jump]').forEach(b => b.onclick = () => {
      analysisCurrent = b.dataset.anJump; switchView('analysis'); $('#main').scrollTop = 0;
    });
  }

  // ---------- 异常克星 · 人物能力（能力档案 / 战绩矩阵 / 能力×异常交互） ----------
  function renderAbilities() {
    const el = $('#view-abilities');
    const abs = D.knowledge.abilities || [];
    const matrix = D.knowledge.scoreMatrix || { columns: [], rows: [] };
    const inter = D.knowledge.interactions || [];
    const stageName = { 0: '序幕', 1: '海洋馆', 2: '雨林', 3: '七峰寺', 4: '终章' };
    let html = `<div class="view-head"><div><h2>人物能力 · 能力 × 异常</h2><div class="sub">异常克星的冲突 = 人物能力 × 异常规则 的交错：谁能做什么、做了什么、对上了什么</div></div></div>`;

    html += `<h4 class="sp-section-title">人物能力档案<span>${abs.length} 人 / 组织</span></h4><div class="ability-grid">`;
    abs.forEach(a => {
      html += `<div class="ability-card">
        <div class="ab-head"><h5>${esc(a.name)}</h5><span class="ab-kind">${esc(a.kind)}</span></div>
        <div class="ab-role">${esc(a.role)}</div>
        <div class="ab-tags">${(a.tags || []).map(t => `<span class="tag">${esc(t)}</span>`).join('')}</div>
        <p class="ab-summary">${esc(a.summary)}</p>
        <div class="ab-abilities">${(a.abilities || []).map(x => `<div class="ab-item"><b>${esc(x.name)}</b><span>${esc(x.desc)}</span></div>`).join('')}</div>
        <div class="ab-records">${(a.records || []).map(r => `<span>${esc(r)}</span>`).join('')}</div>
        ${a.key ? `<p class="ab-key"><b>关键行动</b>${esc(a.key)}</p>` : ''}
        ${a.limit ? `<p class="ab-limit"><b>限制 / 代价</b>${esc(a.limit)}</p>` : ''}
      </div>`;
    });
    html += `</div>`;

    html += `<h4 class="sp-section-title">战绩矩阵<span>三个阶段的名次 · 解密完整度 · 节目组评估幸存率</span></h4>`;
    html += `<div class="matrix-wrap"><table class="matrix-table"><thead><tr><th>选手</th><th>类型</th>${matrix.columns.map(c => `<th>${esc(c)}</th>`).join('')}<th>备注</th></tr></thead><tbody>`;
    matrix.rows.forEach(r => {
      html += `<tr><td class="mx-name">${esc(r.name)}</td><td><span class="mx-kind">${esc(r.kind)}</span></td>`;
      r.cells.forEach(c => {
        const cls = c.includes('第1名') ? 'mx-best' : (/死亡|失败|淘汰|迷失|—/.test(c) ? 'mx-bad' : '');
        html += `<td class="${cls}">${esc(c)}</td>`;
      });
      html += `<td class="mx-rate">${esc(r.rate)}</td><td class="mx-note">${esc(r.note)}</td></tr>`;
    });
    html += `</tbody></table></div>`;

    html += `<h4 class="sp-section-title">能力 × 异常 交互<span>${inter.length} 条</span></h4><table class="rule-table inter-table"><thead><tr><th style="width:7%">阶段</th><th style="width:17%">人物 / 能力</th><th style="width:15%">遭遇的异常</th><th>如何交互</th><th style="width:23%">结果</th></tr></thead><tbody>`;
    inter.forEach(x => {
      html += `<tr>
        <td><span class="inter-stage">${esc(stageName[x.stage] || '')}</span></td>
        <td><b class="inter-who">${esc(x.who)}</b><br><span class="inter-ability">${esc(x.ability)}</span></td>
        <td class="inter-anomaly">${esc(x.anomaly)}</td>
        <td>${esc(x.how)}</td>
        <td>${esc(x.outcome)}${srcTags(x)}</td>
      </tr>`;
    });
    html += `</tbody></table>`;

    el.innerHTML = html;
    bindSources(el);
  }

  // ---------- 实体谱：按系列分组布局 ----------
  const ENT_GROUPS = {
    '大洛山系列': [
      { name: '山神庙系', ids: ['e-shanshen', 'e-miao', 'e-wen'] },
      { name: '异常实体', ids: ['e-shangui'] },
      { name: '大洛村', ids: ['e-cun', 'e-caicai', 'e-longyin'] },
      { name: '景区势力', ids: ['e-jingqu', 'e-hotel', 'e-boss'] },
      { name: '调查方', ids: ['e-baoan'] },
      { name: '幕后黑手', ids: ['e-author'] },
    ],
    '槐坡村系列': [
      { name: '执勤局小队', ids: ['e-qian', 'e-kun', 'e-xunjia', 'e-genjia', 'e-genyi', 'e-xiashi'] },
      { name: '异常实体', ids: ['e-huaishen', 'e-dahuaishu', 'e-yingzi', 'e-zhaoying', 'e-dawu'] },
      { name: '异常物品与知识', ids: ['e-jingzi', 'e-yuyin', 'e-quanshui', 'e-heiyaoshi', 'e-zhenxiang'] },
    ],
    '异常克星系列': [
      { name: '选手与主持', ids: ['e-zhuchiren', 'e-yc-daoshi', 'e-yc-xianzhi', 'e-yc-gaoyang', 'e-yc-kexuejia', 'e-yc-wanneng', 'e-yc-zhen', 'e-yc-zhentan', 'e-yc-zhanxing', 'e-yc-chaosheng', 'e-yc-yuansu', 'e-xuan shou'] },
      { name: '论坛与组织', ids: ['e-yiwenhui', 'e-saike'] },
      { name: '神祇与概念', ids: ['e-yushe', 'e-shenjiao', 'e-kongxuan', 'e-nakelalage', 'e-linghun', 'e-yc-tingguang', 'e-yc-youtong'] },
      { name: '地点与场所', ids: ['e-yc-haiyangguan', 'e-yc-yulin', 'e-yc-qifengsi'] },
      { name: '力量与载体', ids: ['e-wanyou'] },
    ],
    '永夜诗系列': [
      { name: '晶灰市 · 权力与系统', ids: ['e-yy-yihui', 'e-yy-shizheng', 'e-yy-jingwei', 'e-yy-huiguang', 'e-yy-xianzhi'] },
      { name: '晶灰市 · 议员', ids: ['e-yy-sigma', 'e-yy-phi', 'e-yy-alpha', 'e-yy-anshun'] },
      { name: '晶灰市 · 地点与物资', ids: ['e-yy-jinghui', 'e-yy-bowuguan', 'e-yy-caiqu', 'e-yy-shenqian', 'e-yy-baizhang', 'e-yy-heiyaoshi'] },
      { name: '执勤局与外部势力', ids: ['e-yy-zhixingju', 'e-yy-kanzu', 'e-yy-zhen', 'e-yy-kanqi', 'e-yy-kanyin', 'e-yy-kanyi', 'e-yy-kansan', 'e-yy-zhenwu', 'e-yy-taiyi'] },
      { name: '异常物品与概念', ids: ['e-yy-shiju', 'e-yy-bapian', 'e-yy-fujian', 'e-yy-tongdao', 'e-yy-xinyang', 'e-yy-fangkong', 'e-yy-huixing'] },
      { name: '叙事诗与露娜城', ids: ['e-yy-kasili', 'e-yy-yongheng', 'e-yy-gaosi', 'e-yy-lukanu', 'e-yy-luna', 'e-yy-shengyue'] },
    ],
  };
  function entCard(x) {
    return `<div class="entity-card">
      <span class="edit" data-edit="${esc(x.id)}">编辑</span>
      <div class="type">${esc(x.type)} · ${esc(x.series)}</div>
      <h3>${esc(x.name)}</h3>
      <div class="faction">阵营：${esc(x.faction || '—')}</div>
      <div class="desc">${esc(x.desc)}</div>
      <div class="srcs">${(x.sources || []).map(s => `<span class="tag" data-src="${esc(s)}">${esc(s)}</span>`).join('')}</div>
    </div>`;
  }
  function groupEntities(items, series) {
    const groups = ENT_GROUPS[series] || [];
    const used = new Set();
    const out = groups.map(g => {
      const list = items.filter(x => g.ids.includes(x.id));
      list.forEach(x => used.add(x.id));
      return { name: g.name, list };
    });
    const rest = items.filter(x => !used.has(x.id));
    if (rest.length) out.push({ name: '其他', list: rest });
    return out.filter(g => g.list.length);
  }
  function factionGrid(groups) {
    return `<div class="faction-grid">${groups.map((g, i) => `
      <div class="faction-block fc-${i % 6}">
        <div class="faction-head">${esc(g.name)}<span>${g.list.length}</span></div>
        <div class="entity-grid">${g.list.map(entCard).join('')}</div>
      </div>`).join('')}</div>`;
  }
  function renderEntities() {
    const el = $('#view-entities');
    const items = K('entities');
    let html = `<div class="view-head"><div><h2>实体谱</h2><div class="sub">按系列分组：势力格局 / 对立阵营 / 角色概念</div></div><button class="btn primary" id="addEntity">+ 新增实体</button></div>`;
    html += seriesRail('en', items);

    // 大洛山：势力阵营
    const dl = items.filter(x => x.series === '大洛山系列');
    html += `<section class="series-section" id="en-大洛山系列">
      ${sectionHead('大洛山系列', '大洛山 · 势力格局', '按阵营聚合：山神庙系 / 大洛村 / 景区 / 调查方 / 幕后黑手', dl.length)}
      ${factionGrid(groupEntities(dl, '大洛山系列'))}
    </section>`;

    // 槐坡村：对立阵营
    const hp = items.filter(x => x.series === '槐坡村系列');
    const g = groupEntities(hp, '槐坡村系列');
    const human = g.find(x => x.name === '执勤局小队') || { list: [] };
    const anomaly = g.find(x => x.name === '异常实体') || { list: [] };
    const others = g.filter(x => !['执勤局小队', '异常实体'].includes(x.name));
    html += `<section class="series-section" id="en-槐坡村系列">
      ${sectionHead('槐坡村系列', '槐坡村 · 对立阵营', '执勤局小队 ↔ 异常实体：影子替代与「真相」攻防', hp.length)}
      <div class="opposition">
        <div class="oppo-side human"><div class="oppo-title">执勤局 · 调查方</div><div class="entity-grid">${human.list.map(entCard).join('')}</div></div>
        <div class="oppo-vs"><span>VS</span><small>照影 / 真相</small></div>
        <div class="oppo-side anomaly"><div class="oppo-title">异常实体 · 槐神侧</div><div class="entity-grid">${anomaly.list.map(entCard).join('')}</div></div>
      </div>
      ${others.length ? `<div class="oppo-others"><div class="faction-head">异常物品与知识</div><div class="entity-grid">${others.flatMap(x => x.list).map(entCard).join('')}</div></div>` : ''}
    </section>`;

    // 异常克星：角色概念
    const yc = items.filter(x => x.series === '异常克星系列');
    html += `<section class="series-section" id="en-异常克星系列">
      ${sectionHead('异常克星系列', '异常克星 · 角色与概念', '选手主持 / 论坛组织 / 神祇概念 / 力量载体', yc.length)}
      ${factionGrid(groupEntities(yc, '异常克星系列'))}
    </section>`;

    // 永夜诗：城、局与诗
    const yy = items.filter(x => x.series === '永夜诗系列');
    if (yy.length) html += `<section class="series-section" id="en-永夜诗系列">
      ${sectionHead('永夜诗系列', '永夜诗 · 城、局与诗', '晶灰市政议会与市政中心 / 执勤局坎组与震小队 / 八篇叙事诗与露娜城', yy.length)}
      ${factionGrid(groupEntities(yy, '永夜诗系列'))}
    </section>`;

    el.innerHTML = html;
    bindRail(el);
    bindSources(el);
    bindEdits(el, 'entities', renderEntities);
    $('#addEntity').onclick = () => editItem('entities', null, renderEntities);
  }

  // ---------- 线索板：按系列分区 ----------
  function clueCard(x, st) {
    return `<div class="clue-card" data-s="${esc(st)}">
      <h4>${esc(x.title)}</h4>
      <div class="content">${esc(x.content)}</div>
      <div class="foot">
        <select data-status="${esc(x.id)}">${['未解', '存疑', '已解'].map(o => `<option ${o === st ? 'selected' : ''}>${o}</option>`).join('')}</select>
        ${editBtn(x.id)}
      </div>
      ${srcTags(x)}
    </div>`;
  }
  function renderClues() {
    const el = $('#view-clues');
    const items = K('clues');
    let html = `<div class="view-head"><div><h2>线索板</h2><div class="sub">每个系列独立分区，区内按「未解 / 存疑 / 已解」分栏</div></div><button class="btn primary" id="addClue">+ 新增线索</button></div>`;
    html += seriesRail('cl', items);
    SERIES.forEach(s => {
      const list = items.filter(x => x.series === s);
      if (!list.length) return;
      html += `<section class="series-section" id="cl-${s}">
        ${sectionHead(s, s + ' · 线索', '把谜题显式化，标注状态并关联原文出处', list.length)}
        <div class="kanban">`;
      ['未解', '存疑', '已解'].forEach(st => {
        const sub = list.filter(x => x.status === st);
        html += `<div class="kan-col"><h3>${st}<span class="count">${sub.length}</span></h3>`;
        sub.forEach(x => { html += clueCard(x, st); });
        html += `</div>`;
      });
      html += `</div></section>`;
    });
    el.innerHTML = html;
    bindRail(el);
    bindSources(el);
    bindEdits(el, 'clues', renderClues);
    el.querySelectorAll('[data-status]').forEach(s => s.onchange = () => {
      saveEdit('clues', { id: s.dataset.status, status: s.value }); renderClues();
    });
    $('#addClue').onclick = () => editItem('clues', null, renderClues);
  }

  // ---------- 规则拆解 ----------
  // 逐条条文原文：把子项 (1)(2) 折到新行，保留原文不删改
  function ruleTextHtml(t) {
    return esc(t).replace(/\s(?=\(\d+\))/g, '\n');
  }
  function renderRules() {
    const el = $('#view-rules');
    const items = K('rules');                                   // 早期整理的「重点条款」摘录（可编辑）
    const docsAll = (D.ruleDocs && D.ruleDocs.docs) || [];     // 规则文档全量条文（原文逐字）+ 逐条拆解
    const totalItems = docsAll.reduce((n, d) => n + d.total, 0);
    const totalDone = docsAll.reduce((n, d) => n + d.done, 0);
    let html = `<div class="view-head"><div><h2>规则拆解</h2><div class="sub">按系列 → 规则文档 → 逐条条文 · 原文逐字 · 表层含义 vs 隐藏含义</div></div><button class="btn primary" id="addRule">+ 新增规则</button></div>`;
    html += `<div class="rule-stats">
      <div class="rstat"><b>${docsAll.length}</b><span>篇规则文档</span></div>
      <div class="rstat"><b>${totalItems}</b><span>条条文原文（全文收录）</span></div>
      <div class="rstat"><b>${totalDone}</b><span>条已逐条拆解</span></div>
      <div class="rstat"><b>${items.length}</b><span>条重点条款（早期摘要）</span></div>
    </div>
    <div class="rule-source-note">来源说明：条文原文全部取自原文里的规则类文字（须知 / 手册 / 告示 / 规章 / 调查报告 / 论坛公告 / 血书批注），按原文条号逐字收录，点文档右上「原文」可跳到出处；一篇里含多份独立文档（如血书 + 朱砂批注、多版本员工须知）时按文档分段显示。「表层 / 隐藏」为本人据原文与后续剧情整理的解读，非原文内容；尚未拆解的条文只列原文、标「待拆解」。</div>`;
    html += seriesRail('ru', docsAll.length ? docsAll : items);
    SERIES.forEach(s => {
      const list = items.filter(x => x.series === s);
      const docs = docsAll.filter(d => d.series === s);
      if (!list.length && !docs.length) return;
      const dTotal = docs.reduce((n, d) => n + d.total, 0);
      const dDone = docs.reduce((n, d) => n + d.done, 0);
      const sub = `规则文档 ${docs.length} 篇 · 条文 ${dTotal} 条 · 已逐条拆解 ${dDone} 条` + (list.length ? ` · 早期摘要 ${list.length} 条` : '');
      html += `<section class="series-section" id="ru-${s}">
        ${sectionHead(s, s + ' · 规则拆解', sub, dTotal)}`;

      // A. 逐条拆解：规则文档 → 全部条文
      if (docs.length) {
        docs.forEach((d, di) => {
          const open = d.done > 0 && di === 0;
          const hasAnalysis = d.done > 0;
          html += `<details class="rule-doc${hasAnalysis ? ' analyzed' : ''}"${open ? ' open' : ''}>
            <summary>
              <span class="rd-title">${esc(d.doc)}</span>
              <span class="rd-role">${esc(d.role || '')}</span>
              <span class="rd-meta">${d.total} 条${d.parts && d.parts.length > 1 ? ` · ${d.parts.length} 份文档` : ''}${hasAnalysis ? ` · 已拆 ${d.done}` : ' · 仅原文'}</span>
              <span class="rd-src" data-src="${esc(d.srcId)}" title="跳到该规则文档原文">原文 →</span>
            </summary>
            <div class="rd-body">
              ${d.gist ? `<p class="rd-gist">${esc(d.gist)}</p>` : ''}
              <table class="rule-table rd-table"><thead><tr>
                <th style="width:44px">条</th><th${hasAnalysis ? ' style="width:34%"' : ''}>规则原文</th>
                ${hasAnalysis ? '<th>表层含义</th><th>隐藏含义 / 真实机制</th>' : ''}
              </tr></thead><tbody>`;
          const groups = (d.parts && d.parts.length > 1) ? d.parts : [{ label: '', items: d.items }];
          groups.forEach(g => {
            if (g.label) html += `<tr class="rd-part"><td colspan="4">${esc(g.label)}<span>${g.total} 条</span></td></tr>`;
            g.items.forEach(it => {
              html += `<tr><td class="rd-no">${it.no}</td><td class="rule-text">${ruleTextHtml(it.text)}</td>`;
              if (hasAnalysis) {
                html += `<td>${it.surface ? esc(it.surface) : '<span class="rd-todo">待拆解</span>'}</td><td>${it.hidden ? esc(it.hidden) : '<span class="rd-todo">待拆解</span>'}</td>`;
              }
              html += `</tr>`;
            });
          });
          html += `</tbody></table></div></details>`;
        });
      }

      // B. 早期摘要版重点条款（保留可编辑）
      if (list.length) {
        const open = docs.length ? (docs.every(d => d.done === 0)) : true;
        html += `<details class="rule-doc rule-legacy"${open ? ' open' : ''}>
          <summary><span class="rd-title">重点条款拆解（早期摘要版）</span><span class="rd-role">人工摘录</span><span class="rd-meta">${list.length} 条</span></summary>
          <div class="rd-body">`;
        const groups = [], map = {};
        list.forEach(x => {
          const c = x.cat || '未分类';
          if (!map[c]) { map[c] = { name: c, list: [] }; groups.push(map[c]); }
          map[c].list.push(x);
        });
        groups.forEach(g => {
          html += `<div class="rule-group">
            <div class="rule-group-head"><h4>${esc(g.name)}</h4><span>${g.list.length} 条</span></div>
            <table class="rule-table"><thead><tr><th style="width:18%">出处</th><th style="width:20%">条款摘录</th><th>表层含义</th><th>隐藏含义 / 真实机制</th><th style="width:44px"></th></tr></thead><tbody>`;
          g.list.forEach(x => {
            html += `<tr>
              <td>${esc(x.source)}</td><td class="rule-text">${esc(x.text)}</td>
              <td>${esc(x.surface)}</td><td>${esc(x.hidden)}</td>
              <td><span class="mini-edit" data-edit="${esc(x.id)}" style="color:var(--dim);cursor:pointer">编辑</span></td>
            </tr>`;
          });
          html += `</tbody></table></div>`;
        });
        html += `</div></details>`;
      }
      html += `</section>`;
    });
    el.innerHTML = html;
    bindRail(el);
    bindEdits(el, 'rules', renderRules);
    el.querySelectorAll('.rd-src').forEach(t => t.onclick = e => {
      e.preventDefault(); e.stopPropagation();
      openArticle(t.dataset.src);
    });
    $('#addRule').onclick = () => editItem('rules', null, renderRules);
  }

  // ---------- 整体分析（谜题 → 答案 → 规则变化 → 运行原理 → 已证实 / 推测 → 未解） ----------
  let analysisCurrent = null;
  function renderAnalysis() {
    const el = $('#view-analysis');
    const A = D.analysis || { items: [] };
    const items = A.items || [];
    if (!items.length) { el.innerHTML = '<div class="empty">暂无整体分析</div>'; return; }
    if (!analysisCurrent || !items.some(x => x.id === analysisCurrent)) analysisCurrent = items[0].id;
    const x = items.find(i => i.id === analysisCurrent);
    const tagsHtml = arr => `<div class="tl-sources">${(arr || []).map(s => `<span class="tag" data-src="${esc(s)}">原文 ${esc(s)}</span>`).join('')}</div>`;
    let html = `<div class="view-head"><div><h2>整体分析</h2><div class="sub">谜题 → 一句话答案 → 规则的变化过程 → 运行原理 → 原文已证实 / 合理推测 → 未解</div></div></div>`;
    if (A.note) html += `<div class="an-note">${esc(A.note)}</div>`;
    html += `<div class="an-tabs">${items.map(i => `<button class="${i.id === analysisCurrent ? 'active' : ''}" data-an="${esc(i.id)}"><b>${esc(i.name)}</b><span>${esc(i.stage)}</span></button>`).join('')}</div>`;
    html += `<div class="an-card">`;
    html += `<div class="an-head"><div class="an-kicker">${esc(x.series)} · ${esc(x.stage)}</div><h3>${esc(x.title)}</h3><div class="an-level">${esc(x.level || '')}</div></div>`;
    html += `<section class="an-sec an-puzzle"><div class="an-sec-title">谜题</div><blockquote>${esc(x.puzzle)}</blockquote><div class="an-src">出处：<span class="tag" data-src="${esc(x.puzzleSrc)}">原文 ${esc(x.puzzleSrc)}</span></div></section>`;
    html += `<section class="an-sec an-answer"><div class="an-sec-title">一句话答案<span>整理者解读</span></div><div class="an-headline">${esc(x.answer.headline)}</div><p>${esc(x.answer.body)}</p></section>`;
    if (x.scores && x.scores.length) {
      html += `<section class="an-sec"><div class="an-sec-title">${esc(x.scoresTitle || '解谜度')}<span>${x.scores.length} 人</span></div>${x.scoresNote ? `<p class="an-subnote">${esc(x.scoresNote)}</p>` : ''}<table class="an-table"><thead><tr><th style="width:76px">选手</th><th style="width:64px">名次</th><th style="width:64px">解密度</th><th>专家点评（原文）</th><th style="width:62px">出处</th></tr></thead><tbody>` +
        x.scores.map(s => `<tr><td><b>${esc(s.name)}</b></td><td>${esc(s.rank)}</td><td class="an-pct">${esc(s.pct)}</td><td>${esc(s.note)}</td><td><span class="tag" data-src="${esc(s.src)}">${esc(s.src)}</span></td></tr>`).join('') +
        `</tbody></table></section>`;
    }
    if (x.evolution && x.evolution.length) {
      html += `<section class="an-sec"><div class="an-sec-title">${esc(x.evoTitle || '规则的变化过程')}<span>${x.evolution.length} 份文本</span></div><div class="an-evo">`;
      x.evolution.forEach((e, i) => {
        html += `<div class="evo-item"><div class="evo-head"><span class="evo-no">${i + 1}</span><b>${esc(e.ver)}</b>${e.role ? `<span class="evo-role">${esc(e.role)}</span>` : ''}<span class="tag" data-src="${esc(e.src)}">原文 ${esc(e.src)}</span></div>
          <ul class="evo-points">${(e.points || []).map(p => `<li>${esc(p)}</li>`).join('')}</ul>
          ${e.shift ? `<div class="evo-shift"><b>变化在哪</b>${esc(e.shift)}</div>` : ''}</div>`;
      });
      html += `</div>${x.evolutionNote ? `<p class="an-subnote">${esc(x.evolutionNote)}</p>` : ''}</section>`;
    }
    if (x.mechanism && x.mechanism.length) {
      html += `<section class="an-sec"><div class="an-sec-title">${esc(x.mechTitle || '运行原理')}<span>${x.mechanism.length} 步</span></div><div class="mech-list">`;
      x.mechanism.forEach((m, i) => {
        html += `<div class="mech-item"><div class="mech-no">${String(i + 1).padStart(2, '0')}</div><div class="mech-body"><h5>${esc(m.t)}</h5><p>${esc(m.d)}</p>${tagsHtml(m.src)}</div></div>`;
      });
      html += `</div></section>`;
    }
    html += `<div class="an-two">`;
    html += `<section class="an-sec an-fact"><div class="an-sec-title">${esc(x.confirmedTitle || '原文已证实')}<span>${x.confirmed.length} 条</span></div><ul class="an-ev">` +
      x.confirmed.map(c => `<li><p>${esc(c.t)}</p>${tagsHtml(c.src)}</li>`).join('') + `</ul></section>`;
    html += `<section class="an-sec an-guess"><div class="an-sec-title">${esc(x.inferredTitle || '合理推测')}<span>${x.inferred.length} 条</span></div><ul class="an-ev">` +
      x.inferred.map(c => `<li><p>${esc(c.t)}</p>${c.basis ? `<p class="an-basis"><b>依据</b>${esc(c.basis)}</p>` : ''}${tagsHtml(c.src)}</li>`).join('') + `</ul></section>`;
    html += `</div>`;
    if (x.open && x.open.length) {
      html += `<section class="an-sec an-open"><div class="an-sec-title">${esc(x.openTitle || '未解')}<span>${x.open.length} 条</span></div><ul class="an-open-list">` +
        x.open.map(o => `<li><b>${esc(o.q)}</b>${o.note ? `<span>${esc(o.note)}</span>` : ''}</li>`).join('') + `</ul></section>`;
    }
    html += `</div>`;
    el.innerHTML = html;
    el.querySelectorAll('[data-an]').forEach(b => b.onclick = () => { analysisCurrent = b.dataset.an; renderAnalysis(); $('#main').scrollTop = 0; });
    bindSources(el);
  }

  // ---------- 笔记 ----------
  function renderNotes() {
    const el = $('#view-notes');
    let html = `<div class="view-head"><div><h2>我的笔记</h2><div class="sub">自由记录 · 支持标签检索 · 本地保存</div></div><button class="btn primary" id="addNote">+ 新建笔记</button></div>`;
    html += `<div class="note-toolbar"><input id="noteSearch" placeholder="按标题 / 标签 / 内容筛选笔记…"></div><div class="notes-grid" id="notesGrid"></div>`;
    el.innerHTML = html;
    const draw = (kw = '') => {
      const grid = $('#notesGrid');
      const list = user.notes.filter(n => !kw || (n.title + n.tags + n.body).toLowerCase().includes(kw.toLowerCase()));
      grid.innerHTML = list.length ? list.map(n => `<div class="note-card">
        <div class="note-tags">${String(n.tags || '').split(',').filter(Boolean).map(t => `<span class="tag">${esc(t.trim())}</span>`).join('')}</div>
        <h4>${esc(n.title)}</h4><div class="body">${esc(n.body)}</div>
        <div class="foot"><span>${new Date(n.time).toLocaleString('zh-CN')}</span>
          <span><span class="mini-edit" data-edit="${esc(n.id)}" style="cursor:pointer;margin-right:8px">编辑</span><span class="del" data-del="${esc(n.id)}" style="cursor:pointer">删除</span></span></div>
      </div>`).join('') : '<div class="empty">还没有笔记，点右上角新建一条吧</div>';
      grid.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => editNote(user.notes.find(x => x.id === b.dataset.edit)));
      grid.querySelectorAll('[data-del]').forEach(b => b.onclick = () => {
        user.notes = user.notes.filter(x => x.id !== b.dataset.del); save(); renderNotes();
      });
    };
    $('#noteSearch').oninput = e => draw(e.target.value);
    $('#addNote').onclick = () => editNote(null);
    function editNote(note) {
      openModal(note ? '编辑笔记' : '新建笔记', [
        { k: 'title', label: '标题', v: note ? note.title : '' },
        { k: 'tags', label: '标签（用逗号分隔）', v: note ? note.tags : '' },
        { k: 'body', label: '内容', v: note ? note.body : '', type: 'textarea' },
      ], v => {
        if (note) Object.assign(note, v, { time: Date.now() });
        else user.notes.unshift(Object.assign({ id: uid(), time: Date.now() }, v));
        save(); renderNotes(); toast('笔记已保存');
      });
    }
    draw();
  }

  // ---------- 关系图谱：按系列切换 ----------
  let graphSeries = '大洛山系列';
  function renderGraph() {
    const el = $('#view-graph');
    const ents = K('entities'), rels = K('relations');
    const nodes = ents.filter(x => x.series === graphSeries);
    const ids = new Set(nodes.map(n => n.id));
    const edges = rels.filter(r => ids.has(r.source) && ids.has(r.target));
    let html = `<div class="view-head"><div><h2>关系图谱</h2><div class="sub">按系列单独成图 · 拖拽节点 · 点击编辑实体</div></div></div>`;
    const graphSeriesList = SERIES.filter(s => ents.some(x => x.series === s));
    html += `<div class="graph-tabs">${graphSeriesList.map(s => `<button data-gs="${s}" class="${s === graphSeries ? 'active' : ''}">${s}<span>${ents.filter(x => x.series === s).length}</span></button>`).join('')}</div>`;
    html += `<div class="graph-wrap"><svg id="graphSvg" viewBox="0 0 1000 620"></svg>
      <div class="graph-legend">${[...new Set(nodes.map(n => n.type))].map(t => `<span><i class="dot" style="background:${typeColor(t)}"></i>${esc(t)}</span>`).join('')}
      <span class="legend-tip">悬停连线查看关系 · 拖动节点调整布局</span></div></div>`;
    el.innerHTML = html;
    el.querySelectorAll('[data-gs]').forEach(b => b.onclick = () => { graphSeries = b.dataset.gs; renderGraph(); });
    drawGraph(nodes, edges);
  }
  function typeColor(t) {
    const map = { '神祇': '#c8a45c', '异常实体': '#c96f6f', '地点': '#7c9fc0', '地点/设施': '#7c9fc0',
      '地点/组织': '#6fa8a0', '组织': '#8b7fb0', '组织/小队': '#8b7fb0', '人物': '#c98fa0',
      '人物/组织': '#c98fa0', '异常物品': '#7fb08a', '异常物品/系统': '#7fb08a', '法阵/知识': '#9a9a6f',
      '知识/广播': '#9a9a6f', '现象/能力': '#b07f9a', '异常程序': '#b07f9a', '概念': '#8a8f9a',
      '概念/领域': '#8a8f9a', '概念/力量': '#8a8f9a', '组织/论坛': '#8b7fb0', '群体': '#c98fa0' };
    return map[t] || '#8a8f9a';
  }
  function drawGraph(nodes, edges) {
    const svg = $('#graphSvg'); if (!svg) return;
    const W = 1000, H = 620, cx = W / 2, cy = H / 2, R = Math.min(W, H) * 0.38;
    nodes.forEach((n, i) => {
      const ang = (i / nodes.length) * Math.PI * 2;
      n.x = cx + Math.cos(ang) * R * (0.5 + Math.random() * 0.5);
      n.y = cy + Math.sin(ang) * R * (0.5 + Math.random() * 0.5);
      n.vx = 0; n.vy = 0;
    });
    for (let step = 0; step < 160; step++) {
      for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        let dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy || 1;
        const f = 1400 / d2, d = Math.sqrt(d2);
        a.vx -= f * dx / d; a.vy -= f * dy / d; b.vx += f * dx / d; b.vy += f * dy / d;
      }
      edges.forEach(e => {
        const a = nodes.find(n => n.id === e.source), b = nodes.find(n => n.id === e.target);
        if (!a || !b) return;
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
        const f = (d - 120) * 0.008;
        a.vx += f * dx / d; a.vy += f * dy / d; b.vx -= f * dx / d; b.vy -= f * dy / d;
      });
      nodes.forEach(n => {
        n.vx += (cx - n.x) * 0.002; n.vy += (cy - n.y) * 0.002;
        n.x += n.vx * 0.6; n.y += n.vy * 0.6;
        n.vx *= 0.82; n.vy *= 0.82;
        n.x = Math.max(50, Math.min(W - 50, n.x)); n.y = Math.max(30, Math.min(H - 30, n.y));
      });
    }
    let s = '';
    edges.forEach(e => {
      const a = nodes.find(n => n.id === e.source), b = nodes.find(n => n.id === e.target);
      if (!a || !b) return;
      s += `<line class="graph-edge" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"><title>${esc(e.label)}</title></line>`;
    });
    nodes.forEach(n => {
      const c = typeColor(n.type), r = 9;
      s += `<g class="graph-node" data-id="${esc(n.id)}" transform="translate(${n.x},${n.y})">
        <circle r="${r}" fill="${c}"/><text y="${r + 13}">${esc(n.name.length > 7 ? n.name.slice(0, 6) + '…' : n.name)}</text>
        <title>${esc(n.name)} · ${esc(n.type)}</title></g>`;
    });
    svg.innerHTML = s;
    let drag = null;
    svg.querySelectorAll('.graph-node').forEach(g => {
      g.onmousedown = e => { drag = g; e.preventDefault(); };
      g.onclick = () => { const n = nodes.find(x => x.id === g.dataset.id); if (n) openEntityModal(n); };
    });
    svg.onmousemove = e => {
      if (!drag) return;
      const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
      const p = pt.matrixTransform(svg.getScreenCTM().inverse());
      drag.setAttribute('transform', `translate(${p.x},${p.y})`);
    };
    svg.onmouseup = () => drag = null;
    svg.onmouseleave = () => drag = null;
  }
  function openEntityModal(n) {
    openModal(n.name, [
      { k: 'name', label: '名称', v: n.name }, { k: 'type', label: '类型', v: n.type },
      { k: 'faction', label: '阵营', v: n.faction }, { k: 'desc', label: '描述', v: n.desc, type: 'textarea' },
    ], v => { saveEdit('entities', Object.assign({ id: n.id }, v)); renderGraph(); toast('已保存'); });
  }

  // ---------- 检索 ----------
  function renderSearch(q) {
    const el = $('#view-search');
    q = (q == null ? $('#globalSearch').value : q).trim();
    let html = `<div class="view-head"><div><h2>检索</h2><div class="sub">跨原文 / 实体 / 线索 / 规则 / 笔记全文搜索</div></div></div>`;
    if (!q) { el.innerHTML = html + '<div class="empty">请输入关键词，例如「不要回头」「影子」「羽蛇」</div>'; return; }
    const res = [];
    articles.forEach(a => {
      const i = a.body.toLowerCase().indexOf(q.toLowerCase());
      if (i >= 0) res.push({ kind: '原文', title: a.title, text: snippet(a.body, i, q.length), src: a.id });
    });
    ['entities', 'timeline', 'clues', 'rules'].forEach(name => {
      K(name).forEach(x => {
        if (JSON.stringify(x).toLowerCase().includes(q.toLowerCase())) {
          res.push({ kind: ({ entities: '实体', timeline: '时间线', clues: '线索', rules: '规则' })[name],
            title: x.name || x.title || x.text, text: (x.desc || x.content || x.hidden || '').slice(0, 180), src: null });
        }
      });
    });
    user.notes.forEach(n => {
      if ((n.title + n.body + n.tags).toLowerCase().includes(q.toLowerCase()))
        res.push({ kind: '笔记', title: n.title, text: n.body.slice(0, 180), src: null });
    });
    html += `<div class="search-summary">找到 ${res.length} 条与「${esc(q)}」相关的结果</div>`;
    html += res.slice(0, 100).map(r => `<div class="result-card">
      <div class="kind">${esc(r.kind)}${r.src ? ' · ' + esc(r.src) : ''}</div>
      <h4>${r.src ? `<span style="cursor:pointer;color:var(--accent2)" data-src="${esc(r.src)}">${esc(r.title)}</span>` : esc(r.title)}</h4>
      <p>${r.text}</p></div>`).join('') || '<div class="empty">没有匹配结果</div>';
    el.innerHTML = html;
    bindSources(el);
  }
  function snippet(text, i, len) {
    const s = Math.max(0, i - 40), e = Math.min(text.length, i + len + 120);
    let out = esc(text.slice(s, e));
    const kw = esc($('#globalSearch').value.trim());
    if (kw) out = out.replace(new RegExp(kw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), m => `<mark>${m}</mark>`);
    return '…' + out + '…';
  }
  $('#globalSearch').addEventListener('keydown', e => { if (e.key === 'Enter') switchView('search'); });

  // ---------- 事件绑定小工具 ----------
  function bindSources(root) {
    root.querySelectorAll('[data-src]').forEach(t => t.onclick = () => openArticle(t.dataset.src));
  }
  function bindEdits(root, name, rerender) {
    root.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => editItem(name, b.dataset.edit, rerender));
  }

  // ---------- 通用编辑弹窗 ----------
  let modalOnSave = null;
  function openModal(title, fields, onSave) {
    $('#modalTitle').textContent = title;
    $('#modalBody').innerHTML = fields.map(f => `<div class="field">
      <label>${esc(f.label)}</label>
      ${f.type === 'textarea'
        ? `<textarea data-k="${f.k}">${esc(f.v || '')}</textarea>`
        : `<input data-k="${f.k}" value="${esc(f.v || '')}">`}
    </div>`).join('');
    modalOnSave = onSave;
    $('#modalBackdrop').hidden = false;
  }
  function closeModal() { $('#modalBackdrop').hidden = true; modalOnSave = null; }
  $('#modalClose').onclick = closeModal;
  $('#modalCancel').onclick = closeModal;
  $('#modalBackdrop').onclick = e => { if (e.target === $('#modalBackdrop')) closeModal(); };
  $('#modalSave').onclick = () => {
    const v = {};
    $$('#modalBody [data-k]').forEach(el => v[el.dataset.k] = el.value.trim());
    if (modalOnSave) modalOnSave(v);
    closeModal();
  };
  function editItem(name, id, rerender) {
    const item = id ? K(name).find(x => x.id === id) : null;
    const schema = {
      timeline: [['time', '时间标记'], ['title', '标题'], ['desc', '描述', 'textarea'], ['sources', '来源ID（逗号分隔）']],
      entities: [['name', '名称'], ['type', '类型'], ['faction', '阵营'], ['series', '系列'], ['desc', '描述', 'textarea'], ['sources', '来源ID（逗号分隔）']],
      clues: [['title', '标题'], ['status', '状态（未解/存疑/已解）'], ['series', '系列'], ['content', '内容', 'textarea'], ['sources', '来源ID（逗号分隔）']],
      rules: [['source', '出处'], ['cat', '分类（规则文档）'], ['text', '规则原文'], ['surface', '表层含义'], ['hidden', '隐藏含义', 'textarea'], ['series', '系列']],
    }[name] || [];
    const fields = schema.map(([k, label, type]) => {
      let v = item ? (Array.isArray(item[k]) ? item[k].join(',') : item[k]) : '';
      if (!item && k === 'series') v = '大洛山系列';
      if (!item && k === 'status') v = '未解';
      return { k, label, v, type };
    });
    openModal(item ? '编辑' : '新增', fields, v => {
      if (v.sources !== undefined) v.sources = v.sources.split(',').map(s => s.trim()).filter(Boolean);
      const obj = Object.assign({}, item || { id: uid() }, v);
      if (item) saveEdit(name, obj); else addItem(name, obj);
      rerender(); toast('已保存');
    });
  }

  // ---------- 导入导出 ----------
  $('#exportBtn').onclick = () => {
    const blob = new Blob([JSON.stringify(user, null, 2)], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
    a.download = '怪谈档案馆-我的数据.json'; a.click(); URL.revokeObjectURL(a.href);
    toast('已导出');
  };
  $('#importBtn').onclick = () => $('#importFile').click();
  $('#importFile').onchange = e => {
    const f = e.target.files[0]; if (!f) return;
    const r = new FileReader();
    r.onload = () => { try { user = Object.assign({ notes: [], annos: {}, edits: {} }, JSON.parse(r.result)); save(); toast('导入成功'); location.reload(); }
      catch (err) { toast('文件格式错误'); } };
    r.readAsText(f);
  };

  function uid() { return 'u' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  let toastTimer;
  function toast(msg) {
    const t = $('#toast'); t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, 1800);
  }

  // ---------- 启动 ----------
  renderChapters();
  openArticle(articles[0].id);
})();
