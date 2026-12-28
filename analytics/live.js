const el = id => document.getElementById(id);
const format = n => n.toLocaleString('ru-RU');
const date = day => new Date(day).toLocaleDateString('ru-RU', {day:'numeric', month:'short', timeZone:'UTC'});
const sum = a => a.reduce((s,x) => s+x, 0);
const ns = 'http://www.w3.org/2000/svg';
function node(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
let rows, days = 30, pending, timer;
function drawGraph(data) {
  const graph = el('graph');
  const width = graph.clientWidth, height = 205, left = 40, step = (width-left)/days;
  const max = Math.max(4, ...data.map(d => d.a+d.b));
  const scale = 10 ** Math.floor(Math.log10(max/4));
  const peak = 4 * Math.ceil(max / (4*scale)) * scale;
  const svg = document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox', '0 0 '+width+' '+(height+32));
  function shape(tag, attrs, label) {
    const s = document.createElementNS(ns,tag);
    for (const [k,v] of Object.entries(attrs)) s.setAttribute(k,v);
    if (label !== undefined) s.textContent=label;
    svg.append(s);
    return s;
  }
  for (let i=0; i<=4; i++) {
    const y = height*(1-i/4)+5;
    shape('line',{x1:left,x2:width,y1:y,y2:y});
    shape('text',{x:left-9,y:y+4,'text-anchor':'end'},(peak*i/4).toLocaleString('ru-RU',{notation:'compact'}));
  }
  const labels = Math.min(days, Math.max(2,Math.floor((width-left)/84)));
  for(let i=0;i<labels;i++){
    const j = Math.round(i*(days-1)/(labels-1));
    shape('text',{x:i===0?left:i===labels-1?width:left+step*(j+.5),y:height+26,
      'text-anchor':i===0?'start':i===labels-1?'end':'middle'},date(data[j].day));
  }
  function describe(d) {
    return date(d.day)+' · Измерения '+format(d.a)+' · Отметки '+format(d.b);
  }
  data.forEach((d,i) => {
    const x = left+step*i, w = Math.min(48,step*.8);
    let y=height+5;
    for (const [count,color] of [[d.a,'var(--green)'],[d.b,'var(--violet)']]) {
      const h = count/peak*height;
      y-=h;
      shape('rect',{x:x+(step-w)/2,y,width:w,height:h,rx:Math.min(3,h/3),fill:color});
    }
    const target = shape('rect',{x,y:0,width:step,height:height+5,class:'hit',tabindex:0,'aria-label':describe(d)});
    target.onfocus = target.onpointerenter = target.onclick = () => { el('detail').textContent=describe(d); };
  });
  graph.replaceChildren(svg);
  const empty = data.every(d => !d.a && !d.b);
  if (empty) {
    const note = node('div',undefined,'empty');
    note.append(node('span','За этот период пакетов нет'));
    graph.append(note);
  }
  el('detail').textContent=empty?'Тестовые пакеты исключены.':describe(data.at(-1));
}

function trackFor(counts, total = sum(counts), mode = false){
  const track = document.createElementNS(ns,'svg');
  track.setAttribute('class','track');
  track.setAttribute('aria-hidden','true');
  let offset = 0;
  counts.forEach((n,i)=>{
    const width = n/Math.max(1,total)*100;
    const item = document.createElementNS(ns,'rect');
    item.setAttribute('class',mode?'mode':'segment'+i);
    item.setAttribute('x',offset+'%');
    item.setAttribute('width',width+'%');
    item.setAttribute('height','100%');
    track.append(item);
    offset+=width;
  });
  return track;
}

function render(){
  if (!rows) return;
  const data=rows.slice(-days);
  const totals=data[0].counts.map((_,i)=>sum(data.map(d=>d.counts[i])));
  el('period').textContent=date(data[0].day)+' — '+date(data.at(-1).day)+' · UTC';
  el('cards').replaceChildren();
  for (const [title,value,description] of [
    ['Измерения',sum(totals.slice(0,10)),'Автоматические проверки'],
    ['Отметки агента',sum(totals.slice(10)),'Задачи без замера'],
    ['Принятые серии',totals[8],'Из '+format(totals[8]+totals[9])+' серий'],
    ['Регрессии',totals[1]+totals[5],'Основные и контрольные'],
  ]) {
    const card=node('article',undefined,'panel');
    card.append(node('div',title),node('strong',format(value)),node('p',description));
    el('cards').append(card);
  }
  const checks=el('outcomes'), modes=el('modes');
  checks.replaceChildren(); modes.replaceChildren();
  const results=['Успех','Регрессия','Разные результаты','Мало данных'];
  for (const [title,counts,keys] of [
    ['Основные',totals.slice(0,4),results],['Контрольные',totals.slice(4,8),results],
    ['Серии',totals.slice(8,10),['Принято','Отклонено']],
  ]) {
    const row=node('div',undefined,'row'), track=trackFor(counts), legend=node('div',undefined,'key');
    row.append(title,node('b',format(sum(counts))));
    counts.forEach((n,i)=>{
      legend.append(node('b',keys[i]+' '+format(n),'segment'+i));
    });
    checks.append(row,track,legend);
  }
  ['Производительность','Стоимость','Поиск ошибок','Нагрузка','Очистка'].forEach((name,i)=>{
    const n=totals[i+10], row=node('div',undefined,'row'), track=trackFor([n],sum(totals.slice(10)),true);
    row.append(name,node('b',format(n)));
    modes.append(row,track);
  });
  const table=node('table');
  for(const [i,values] of [['Дата UTC','Измерения','Отметки'], ...data.slice().reverse().map(d=>[d.day,format(d.a),format(d.b)])].entries()){
    const tr=node('tr');
    tr.append(...values.map(v=>node(i?'td':'th',v)));
    table.append(tr);
  }
  el('table').replaceChildren(table);
  drawGraph(data);
}

function clearData(){
  rows=null;
  el('content').hidden=true;
  for(const id of ['cards','outcomes','modes','graph','detail','table','period']) el(id).replaceChildren();
  el('asof').textContent='';
}
async function refresh(){
  if (pending || document.hidden) return;
  clearTimeout(timer);
  const controller = new AbortController();
  pending = controller;
  el('refresh').disabled=true;
  const timeout=setTimeout(()=>controller.abort(),9000);
  try{
    const response=await fetch('/dashboard/api',{cache:'no-store',redirect:'manual',credentials:'same-origin',signal:controller.signal});
    if (pending!==controller) return;
    if (response.type==='opaqueredirect'||[401,403].includes(response.status)){
      clearData();
      el('status').className='';el('status').textContent='Вход';
      const link=node('a','Войти заново ↗');link.href='/dashboard';
      el('notice').replaceChildren('Сессия завершена. ',link);el('notice').hidden=false;
      return;
    }
    if(!response.ok) throw Error();
    const {asOf,results}=await response.json();
    if (pending!==controller) return;
    const today=Date.parse(asOf.slice(0,10));
    const map=new Map(Array.from({length:90},(_,i)=>[new Date(today-(89-i)*86400000).toISOString().slice(0,10),Array(15).fill(0)]));
    for(const {day,bucket,n} of results) if(map.has(day)) map.get(day)[bucket]=n;
    rows=Array.from(map,([day,counts])=>({day,counts,a:sum(counts.slice(0,10)),b:sum(counts.slice(10))}));
    el('content').hidden=false;el('notice').hidden=true;
    el('asof').textContent='Обновлено '+asOf.slice(11,19)+' UTC · 15 с';
    el('status').className='good';el('status').textContent='В сети';
    render();
  }catch{
    if(pending!==controller) return;
    clearData();
    el('status').className='';el('status').textContent='Нет связи';
    el('notice').textContent='Не удалось обновить статистику. Повтор через 15 секунд.';el('notice').hidden=false;
  }finally{
    clearTimeout(timeout);
    if(pending===controller){
      pending=null;el('refresh').disabled=false;
      if(!document.hidden && el('status').textContent!=='Вход') timer=setTimeout(refresh,15000);
    }
  }
}
function pause(){
  clearTimeout(timer);
  pending?.abort();pending=null;
  el('refresh').disabled=false;
  clearData();
}
for(const button of document.querySelectorAll('[data-days]')) button.onclick=()=>{
  days=Number(button.dataset.days);
  for(const b of document.querySelectorAll('[data-days]')) b.setAttribute('aria-pressed',String(b===button));
  render();
};
el('refresh').onclick=refresh;
el('logout').onclick=pause;
window.addEventListener('resize',()=>{if(rows) drawGraph(rows.slice(-days));});
window.addEventListener('pagehide',pause);
window.addEventListener('pageshow',refresh);
document.addEventListener('visibilitychange',()=>document.hidden?pause():refresh());
refresh();
