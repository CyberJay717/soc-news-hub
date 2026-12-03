/* SOC News Hub — static GitHub Pages starter.
 * All third-party feed content is rendered as text, never injected as HTML.
 * Personal data is stored solely in the current browser.
 */
(() => {
  'use strict';
  const STORAGE_KEY = 'socNewsHub.personal.v1';
  const emptyState = () => ({saved:{}, notes:{}, read:{}, hiddenSources:[], watchlist:[], mix:false});
  const $ = (selector) => document.querySelector(selector);
  const state = loadState();
  let feed = {articles:[], sources:[], generated_at:null};
  let currentTab = 'all';
  let currentSource = 'all';
  let query = '';
  let editingNoteId = null;
  let toastTimer = null;

  function loadState() {
    try {
      const obj = JSON.parse(localStorage.getItem(STORAGE_KEY));
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return emptyState();
      const base = emptyState();
      return {
        saved: validMap(obj.saved), notes: validMap(obj.notes), read: validMap(obj.read),
        hiddenSources: Array.isArray(obj.hiddenSources) ? obj.hiddenSources.filter(v => typeof v === 'string').slice(0,500) : [],
        watchlist: Array.isArray(obj.watchlist) ? obj.watchlist.filter(v => typeof v === 'string').map(v => v.toLowerCase()).slice(0,100) : [],
        mix: Boolean(obj.mix)
      };
    } catch { return emptyState(); }
  }
  function validMap(value) {return value && typeof value === 'object' && !Array.isArray(value) ? value : {};}
  function persist() {
    try {localStorage.setItem(STORAGE_KEY, JSON.stringify(state));return true;}
    catch {toast('Unable to save; browser storage is full or blocked.');return false;}
  }
  function toast(message) {
    const target = $('#toast');target.textContent = message;target.classList.add('show');
    window.clearTimeout(toastTimer);toastTimer = window.setTimeout(() => target.classList.remove('show'), 3600);
  }
  function safeLink(value) {
    try {const url = new URL(value);return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null;}
    catch {return null;}
  }
  function make(tag, cls, text) {
    const element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text !== undefined) element.textContent = String(text);
    return element;
  }
  function prettyTime(value) {
    if (!value) return 'Awaiting first run';
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return 'Unknown';
    return new Intl.DateTimeFormat(undefined, {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(date);
  }
  function relativeTime(value) {
    const diff = Date.now() - new Date(value).getTime();
    if (!Number.isFinite(diff)) return 'Date unknown';
    if (diff < 3600000) return Math.max(1,Math.floor(diff/60000)) + 'm ago';
    if (diff < 86400000) return Math.floor(diff/3600000) + 'h ago';
    return Math.max(1,Math.floor(diff/86400000)) + 'd ago';
  }
  function sourceAllowed(article) {return !state.hiddenSources.includes(article.source_id);}
  function savedArticles() {
    return Object.values(state.saved).filter(item => item && typeof item === 'object' && typeof item.id === 'string' && safeLink(item.url)).slice(0,3000);
  }
  function getBaseArticles() {
    return currentTab === 'saved' ? savedArticles() : feed.articles;
  }
  function score(article) {
    const blob = `${article.title || ''} ${article.summary || ''}`.toLowerCase();
    let matches = 0;
    for (const term of state.watchlist) if (term && blob.includes(term)) matches++;
    const recency = Number.isFinite(Date.parse(article.published_at)) ? Date.parse(article.published_at)/1e11 : 0;
    return matches * 1000 + recency;
  }
  function shownArticles() {
    let result = getBaseArticles().filter(sourceAllowed);
    if (currentTab === 'news') result = result.filter(a => a.category === 'News');
    if (currentTab === 'community') result = result.filter(a => a.category === 'Community Chatter');
    if (currentSource !== 'all') result = result.filter(a => a.source_id === currentSource);
    const term = query.trim().toLowerCase();
    if (term) result = result.filter(a => `${a.title || ''} ${a.summary || ''} ${a.source || ''}`.toLowerCase().includes(term));
    result = result.slice().sort((a,b) => {
      if (state.mix && currentTab !== 'saved') return score(b) - score(a);
      return Date.parse(b.published_at) - Date.parse(a.published_at);
    });
    return result;
  }
  function renderArticle(article) {
    const card = make('article', `article${state.read[article.id] ? ' read' : ''}`);
    const meta = make('div','article-meta');
    const tag = make('span',`tag${article.category === 'Community Chatter' ? ' community' : ''}`,article.category || 'News');
    meta.append(tag, make('span','',article.source || 'Unknown source'),make('span','','•'),make('span','',relativeTime(article.published_at)));
    const title = make('h3');
    const link = make('a','',article.title || 'Untitled article');
    const url = safeLink(article.url);
    if (!url) return null;
    link.href=url;link.target='_blank';link.rel='noopener noreferrer';
    link.addEventListener('click',() => {state.read[article.id]=true;persist();render();});
    title.appendChild(link);
    const summary = make('p','',article.summary || 'Read the original publisher for the full article.');
    const actions = make('div','article-actions');
    const isSaved = Boolean(state.saved[article.id]);
    const save = make('button',isSaved?'saved':'',isSaved?'★ Saved':'☆ Save');save.type='button';
    save.addEventListener('click',() => {
      if (state.saved[article.id]) delete state.saved[article.id];
      else state.saved[article.id] = articleSnapshot(article);
      persist();render();
    });
    const read = make('button','',state.read[article.id]?'◉ Mark unread':'○ Mark read');read.type='button';
    read.addEventListener('click',() => {if(state.read[article.id])delete state.read[article.id];else state.read[article.id]=true;persist();render();});
    const note = make('button','',state.notes[article.id]?'✎ Edit note':'✎ Add note');note.type='button';
    note.addEventListener('click',() => openNote(article));
    const copy = make('button','','⧉ Copy Markdown');copy.type='button';
    copy.addEventListener('click',() => {
      const md = `- [${(article.title || '').replace(/\]/g,'\\]')}](${url}) — ${article.source || 'Source'} (${article.published_at || 'undated'})`;
      if (navigator.clipboard?.writeText) navigator.clipboard.writeText(md).then(() => toast('Markdown copied.')).catch(() => toast('Clipboard unavailable.'));
      else toast('Clipboard unavailable in this browser.');
    });
    actions.append(save,read,note,copy);
    card.append(meta,title,summary,actions);
    return card;
  }
  function articleSnapshot(article) {
    return {
      id:String(article.id).slice(0,100), title:String(article.title || '').slice(0,260),
      url:String(article.url || '').slice(0,1500), summary:String(article.summary || '').slice(0,420),
      source:String(article.source || '').slice(0,100), source_id:String(article.source_id || '').slice(0,100),
      category:String(article.category || 'News').slice(0,100), published_at:String(article.published_at || '').slice(0,50)
    };
  }
  function renderStats() {
    $('#stat-articles').textContent = String(feed.articles.length);
    $('#stat-sources').textContent = String(feed.sources.length);
    $('#stat-saved').textContent = String(savedArticles().length);
    $('#saved-count').textContent = String(savedArticles().length);
    $('#stat-refreshed').textContent = feed.last_successful_fetch ? prettyTime(feed.last_successful_fetch) : '—';
  }
  function renderSources() {
    const select = $('#source-filter');
    select.replaceChildren(new Option('All sources','all'));
    feed.sources.filter(s => !state.hiddenSources.includes(s.id)).forEach(source => select.add(new Option(source.name,source.id)));
    if (![...select.options].some(o => o.value === currentSource)) currentSource='all';
    select.value = currentSource;
  }
  function renderTrending() {
    const topics = ['phishing','ransomware','zero-day','vulnerability','exploit','malware','cloud','identity','supply chain','AI','CISA','Microsoft','detection'];
    const cutoff = Date.now() - 96*60*60*1000;
    const recent = feed.articles.filter(a => sourceAllowed(a) && Date.parse(a.published_at)>=cutoff);
    const counts = topics.map(topic => ({topic,count:recent.filter(a => `${a.title} ${a.summary}`.toLowerCase().includes(topic.toLowerCase())).length}));
    const best = counts.filter(x => x.count).sort((a,b) => b.count-a.count).slice(0,6);
    const target = $('#trending-topics');target.replaceChildren();
    if (!best.length) {target.append(make('p','muted micro','No trending signals yet.'));return;}
    best.forEach(({topic,count}) => {const row = make('div','trend');row.append(make('span','',topic),make('b','',String(count)));target.append(row);});
  }
  function renderChips() {
    const target = $('#watchlist-chips');target.replaceChildren();
    if (!state.watchlist.length) {target.append(make('p','muted micro','No topics followed yet.'));return;}
    state.watchlist.forEach(word => target.append(make('span','chip',word)));
  }
  function render() {
    renderStats();renderTrending();renderChips();
    $('#mix-toggle').checked = state.mix;
    document.querySelectorAll('[data-tab]').forEach(el => el.classList.toggle('active',el.dataset.tab === currentTab));
    const articles=shownArticles();
    $('#result-count').textContent=`${articles.length} result${articles.length === 1 ? '' : 's'}`;
    const target=$('#articles');target.replaceChildren();
    for (const article of articles.slice(0,500)) {const card=renderArticle(article);if(card)target.append(card);}
    const message=$('#feed-message');
    if (!feed.articles.length && currentTab !== 'saved') message.textContent='No feed articles yet. After publishing, run “Refresh feeds and deploy Pages” in the GitHub Actions tab.';
    else if (!articles.length) message.textContent='No articles match these filters. Try changing the source, tab, or search term.';
    else message.textContent='';
  }
  async function fetchArticles(force=false) {
    if (force) $('#feed-message').textContent='Checking the latest published feed...';
    try {
      const response = await fetch(`./data/articles.json?t=${Date.now()}`,{cache:'no-store'});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result=await response.json();
      if (!Array.isArray(result.articles)||!Array.isArray(result.sources)) throw new Error('Feed data format invalid');
      feed={...result,articles:result.articles.filter(a => a && typeof a.id === 'string' && safeLink(a.url) && typeof a.title === 'string'),sources:result.sources};
      renderSources();render();
      if (force) toast('Published feed checked. New articles depend on the hourly GitHub Action.');
    } catch(e) {
      $('#feed-message').textContent='Unable to load the published RSS archive. Check GitHub Actions and Pages deployment settings.';
      if (force) toast('Feed could not be loaded.');
    }
  }
  function openNote(article) {
    editingNoteId=article.id;
    $('#note-heading').textContent=state.notes[article.id]?'Edit article note':'New article note';
    $('#note-article').textContent=article.title;
    $('#note-text').value=String(state.notes[article.id] || '');
    $('#note-dialog').showModal();
    // Keep a minimal snapshot, so notes can be found under Saved after feed expiry.
    state.saved[article.id]=articleSnapshot(article);
    persist();
  }
  function editPreferences() {
    $('#watch-terms').value=state.watchlist.join(', ');
    const target=$('#source-preferences');target.replaceChildren();
    for (const source of feed.sources) {
      const label=make('label');const input=make('input');input.type='checkbox';input.value=source.id;
      input.checked=!state.hiddenSources.includes(source.id);
      label.append(input,make('span','',source.name));target.append(label);
    }
    $('#preferences-dialog').showModal();
  }
  function savePreferences() {
    state.watchlist=[...new Set($('#watch-terms').value.split(',').map(s => s.toLowerCase().trim()).filter(Boolean))].slice(0,100);
    state.hiddenSources=[...$('#source-preferences').querySelectorAll('input:not(:checked)')].map(el => el.value);
    persist();renderSources();render();$('#preferences-dialog').close();toast('Personal preferences saved on this device.');
  }
  function exportData() {
    const blob=new Blob([JSON.stringify({schema:'soc-news-hub-personal-v1',exported_at:new Date().toISOString(),personal:state},null,2)],{type:'application/json'});
    const url=URL.createObjectURL(blob);const a=make('a');a.href=url;a.download='soc-news-hub-personal-backup.json';a.click();
    setTimeout(() => URL.revokeObjectURL(url),1000);
    toast('Personal backup exported. Keep the file private.');
  }
  async function importData(file) {
    if(!file || file.size>5_000_000){toast('Choose a valid JSON backup under 5 MB.');return;}
    try {
      const obj=JSON.parse(await file.text());
      if(obj.schema!=='soc-news-hub-personal-v1'||!obj.personal)throw new Error('not a personal backup');
      const p=obj.personal;
      if(p.saved && typeof p.saved==='object') {
        for(const [id,item] of Object.entries(p.saved)) if(/^[a-f0-9]{20}$/.test(id) && item && typeof item==='object' && safeLink(item.url)) state.saved[id]=articleSnapshot(item);
      }
      if(p.notes && typeof p.notes==='object') {
        for(const [id,note] of Object.entries(p.notes)) if(/^[a-f0-9]{20}$/.test(id) && typeof note==='string')state.notes[id]=note.slice(0,12000);
      }
      if(p.read && typeof p.read==='object') for(const id of Object.keys(p.read)) if(/^[a-f0-9]{20}$/.test(id) && p.read[id])state.read[id]=true;
      if(Array.isArray(p.watchlist))state.watchlist=p.watchlist.filter(x => typeof x==='string').map(x => x.toLowerCase().slice(0,70)).slice(0,100);
      if(Array.isArray(p.hiddenSources))state.hiddenSources=p.hiddenSources.filter(x => typeof x==='string').slice(0,500);
      state.mix=Boolean(p.mix);persist();renderSources();render();toast('Personal backup imported.');
    } catch {toast('Could not read the backup file.');}
    $('#import-file').value='';
  }
  document.querySelectorAll('[data-tab]').forEach(el => el.addEventListener('click',() => {currentTab=el.dataset.tab;render();}));
  $('#search').addEventListener('input',e => {query=e.target.value;render();});
  $('#source-filter').addEventListener('change',e => {currentSource=e.target.value;render();});
  $('#mix-toggle').addEventListener('change',e => {state.mix=e.target.checked;persist();render();});
  $('#refresh-button').addEventListener('click',() => fetchArticles(true));
  $('#preferences-button').addEventListener('click',editPreferences);
  $('#watchlist-button').addEventListener('click',editPreferences);
  $('#preferences-save').addEventListener('click',savePreferences);
  $('#preferences-cancel').addEventListener('click',() => $('#preferences-dialog').close());
  $('#note-form').addEventListener('submit',e => {e.preventDefault();if (editingNoteId){state.notes[editingNoteId]=$('#note-text').value.slice(0,12000);persist();render();}$('#note-dialog').close();toast('Private note saved.');});
  $('#note-cancel').addEventListener('click',() => $('#note-dialog').close());
  $('#backup-button').addEventListener('click',exportData);
  $('#import-button').addEventListener('click',() => $('#import-file').click());
  $('#import-file').addEventListener('change',e => importData(e.target.files?.[0]));
  fetchArticles();
  window.setInterval(() => fetchArticles(false), 60*60*1000);
})();
