const events = document.querySelector('#events');
const feeds = document.querySelector('#feeds');
const progress = document.querySelector('#progress');
const statusNames = {review:'قيد المراجعة', proposed:'مقترح', unchanged:'بقي على حاله', implemented:'دخل حيز التنفيذ', unclear:'غير واضح'};
const sourceNames = {rss_content:'النص من خلاصة الناشر', article:'النص من صفحة المقال', rss_summary:'التحليل يستند إلى مقتطف الخلاصة'};
const dateFormat = new Intl.DateTimeFormat('ar-SY', {dateStyle:'medium', timeZone:'Asia/Damascus'});
const timeFormat = new Intl.DateTimeFormat('ar-SY', {dateStyle:'medium', timeStyle:'short', timeZone:'Asia/Damascus'});
let lastUpdate;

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
  progress.textContent = data.running ? [stats,'جارٍ التحديث…'].filter(Boolean).join(' · ') :
    [stats, data.pending_count ? `${data.pending_count} مقارنات بانتظار التحليل` : ''].filter(Boolean).join(' · ') || 'جارٍ انتظار التحديث الأول…';
  if (lastUpdate === data.updated) return;
  lastUpdate = data.updated;
  feeds.replaceChildren();
  for (const feed of data.feeds) {
    const row = append(feeds,'li');
    sourceLink(row,feed.name,feed.url);
    append(row,'span',feed.status === 'ok' ? `${feed.count} مقالاً حديثاً` : 'تعذّر جلب الخلاصة');
  }
  events.replaceChildren();
  if (!data.events.length) {
    append(events,'p',data.updated ? 'لم تتوفّر تغطية متطابقة من مصدرين بعد.' : 'ننتظر التغطيات الأولى من المصادر.','notice');
  }
  for (const event of data.events) {
    const section = append(events,'section','','event');
    append(section,'h3',event.title);
    append(section,'p',dateFormat.format(new Date(event.published)) + ` · ${event.articles.length} مصادر`,'meta');
    const grid = append(section,'div','','grid');
    event.articles.forEach(article=>renderArticle(grid,article));
  }
}

async function poll() {
  try {
    const response = await fetch('/api/events');
    if (!response.ok) throw Error('Feed unavailable');
    render(await response.json());
  } catch {
    progress.textContent = 'تعذّر الاتصال بالخادم المحلي. ستُعاد المحاولة تلقائياً.';
  } finally {
    setTimeout(poll, 8000);
  }
}
poll();
