const form = document.querySelector('#source-form');
const list = document.querySelector('#sources');
const formStatus = document.querySelector('#form-status');
const listStatus = document.querySelector('#list-status');
const count = new Intl.NumberFormat('ar-SY');
const date = new Intl.DateTimeFormat('ar-SY',{dateStyle:'short',timeStyle:'short',timeZone:'Asia/Damascus'});
const labels = {ok:'تعمل',error:'تعذّر الجلب',pending:'بانتظار أول فحص'};
let lastSources;

function element(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

async function loadSources() {
  try {
    const response = await fetch('/api/admin/sources');
    if (!response.ok) throw Error('Source list unavailable');
    const {sources} = await response.json();
    listStatus.textContent = `${count.format(sources.length)} خلاصات`;
    const key = JSON.stringify(sources);
    if (key === lastSources) return;
    lastSources = key;
    list.replaceChildren();
    for (const source of sources) {
      const item = element(list,'li','');
      item.className = 'result';
      element(item,'h3',source.name);
      const link = element(item,'a',source.url);
      link.href = source.url;
      link.dir = 'ltr';
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      const status = element(item,'p',[
        labels[source.status] || source.status,
        source.status === 'ok' ? `${count.format(source.count)} مقالات حديثة` : '',
        source.checked_at ? date.format(new Date(source.checked_at)) : ''
      ].filter(Boolean).join(' · '));
      status.className = 'meta';
    }
  } catch {
    listStatus.textContent = 'تعذّر تحميل الخلاصات.';
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  const submit = form.querySelector('button');
  submit.disabled = true;
  formStatus.textContent = 'جارٍ إضافة المصدر…';
  try {
    const response = await fetch('/api/admin/sources', {
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    const result = await response.json();
    if (!response.ok) {
      formStatus.textContent = typeof result.detail === 'string' ? result.detail : 'تحقّق من الاسم والرابط.';
      return;
    }
    form.reset();
    formStatus.textContent = 'أُضيف المصدر. سيتحقّق العامل منه تلقائياً.';
    await loadSources();
  } catch {
    formStatus.textContent = 'تعذّر حفظ المصدر. أعد المحاولة.';
  } finally {
    submit.disabled = false;
  }
});
loadSources();
setInterval(loadSources, 8000);
