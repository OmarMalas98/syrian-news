const events = document.querySelector('#events');
const feeds = document.querySelector('#feeds');
const progress = document.querySelector('#progress');
const statusNames = {review:'قيد المراجعة', proposed:'مقترح', unchanged:'بقي على حاله', implemented:'دخل حيز التنفيذ', unclear:'غير واضح'};
const sourceNames = {rss_content:'النص من خلاصة الناشر', article:'النص من صفحة المقال', rss_summary:'التحليل يستند إلى مقتطف الخلاصة'};
const dateFormat = new Intl.DateTimeFormat('ar-SY', {dateStyle:'medium', timeZone:'Asia/Damascus'});
const timeFormat = new Intl.DateTimeFormat('ar-SY', {dateStyle:'medium', timeStyle:'short', timeZone:'Asia/Damascus'});
let lastUpdate;
let requestNumber = 0;
let offset = 0;
let query = '';
const pageSize = 12;
const eventId = new URLSearchParams(location.search).get('event');
const next = document.querySelector('#next');
const previous = document.querySelector('#previous');

function append(parent, tag, text = '', className = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  parent.append(node);
  return node;
}

function sourceLink(parent, text, url) {
  const link = append(parent,'a',text);
  if (new URL(url).protocol === 'https:') link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
}

function label(parent, term, value) {
  if (!value) return;
  append(parent,'dt',term);
  append(parent,'dd',value);
}

function renderArticle(grid, article) {
  const card = append(grid,'article','','result');
  append(card,'h4',article.publisher);
  sourceLink(card,article.title,article.url);
  append(card,'p',dateFormat.format(new Date(article.published)) + ' · ' + sourceNames[article.text_source],'meta');
  const analysis = article.analysis;
  if (analysis.error || !analysis.claim_matched) {
    append(card,'p',analysis.error || 'تعذّر مطابقة اقتباس يدعم التحليل.','notice');
    return;
  }
  const fields = append(card,'dl');
  label(fields,'ماذا يقول المقال؟',analysis.claim);
  label(fields,'صاحب التصريح',analysis.speaker);
  label(fields,'المكان',analysis.place);
  if (analysis.status !== 'unclear') label(fields,'الحالة',statusNames[analysis.status]);
  append(card,'blockquote',analysis.quote);
  if (analysis.framing && analysis.framing_matched) {
    append(card,'p',analysis.framing,'framing');
    append(card,'blockquote',analysis.framing_quote);
  }
}

function render(data) {
  const healthy = data.feeds.filter(feed=>feed.status==='ok').length;
  const stats = data.updated ? `${data.article_count} مقال · ${healthy}/${data.feeds.length} مصادر · ${timeFormat.format(new Date(data.updated))}` : '';
  progress.textContent = data.error || (data.running ? [stats,'جارٍ التحديث…'].filter(Boolean).join(' · ') :
    [stats, data.pending_count ? `${data.pending_count} مقارنات بانتظار التحليل` : ''].filter(Boolean).join(' · ') || 'جارٍ انتظار التحديث الأول…');
  const key = JSON.stringify([data.updated,offset,query,data.events.map(event=>event.id)]);
  if (lastUpdate === key) return;
  lastUpdate = key;
  feeds.replaceChildren();
  for (const feed of data.feeds) {
    const row = append(feeds,'li');
    sourceLink(row,feed.name,feed.url);
    append(row,'span',feed.status === 'ok' ? `${feed.count} مقالاً حديثاً` :
      feed.status === 'pending' ? 'بانتظار أول فحص' : 'تعذّر جلب الخلاصة');
  }
  events.replaceChildren();
  if (!data.events.length) {
    append(events,'p',query ? 'لا توجد نتائج لهذا البحث.' : data.updated ? 'لم تتوفّر تغطية متطابقة من مصدرين بعد.' : 'ننتظر التغطيات الأولى من المصادر.','notice');
  }
  for (const event of data.events) {
    const section = append(events,'section','','event');
    const title = append(section,'h3');
    const permalink = append(title,'a',event.title,'event-title');
    permalink.href = '/?event=' + encodeURIComponent(event.id);
    append(section,'p',dateFormat.format(new Date(event.published)) + ` · ${event.articles.length} مصادر`,'meta');
    const grid = append(section,'div','','grid');
    event.articles.forEach(article=>renderArticle(grid,article));
  }
  previous.hidden = offset===0;
  next.hidden = data.next_offset===null;
}

async function load() {
  const current = ++requestNumber;
  try {
    const params = new URLSearchParams({q:query,offset,limit:pageSize});
    const response = await fetch('/api/events?' + params);
    if (!response.ok) throw Error('Feed unavailable');
    const data = await response.json();
    if (current === requestNumber) render(data);
  } catch {
    if (current === requestNumber) progress.textContent = 'تعذّر الاتصال بالخادم. ستُعاد المحاولة تلقائياً.';
  }
}

document.querySelector('#search').addEventListener('submit', event=>{
  event.preventDefault();
  query = document.querySelector('#query').value.trim();
  offset = 0;
  load();
});
document.querySelector('#reset').addEventListener('click', ()=>{
  document.querySelector('#query').value = '';
  query = '';
  offset = 0;
  load();
});
next.addEventListener('click', ()=>{offset+=pageSize;load();});
previous.addEventListener('click', ()=>{offset=Math.max(0,offset-pageSize);load();});

async function showEvent() {
  document.querySelector('#search').hidden = true;
  progress.textContent = '';
  if (!/^\d+$/.test(eventId)) {
    append(events,'p','المقارنة غير موجودة.','notice');
    return;
  }
  try {
    const response = await fetch('/api/events/' + eventId);
    if (!response.ok) throw Error('Comparison unavailable');
    const event = await response.json();
    render({events:[event],feeds:[],next_offset:null});
    progress.textContent = '';
  } catch {
    append(events,'p','المقارنة غير موجودة أو تعذّر تحميلها.','notice');
  }
}
if (eventId !== null) showEvent();
else {
  load();
  setInterval(load, 8000);
}
