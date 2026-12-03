'use strict';
const $=s=>document.getElementById(s);
const el=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n;};
let bridge,games=[],recent=[],filter='全部',scanning=false,scanError='';
async function call(name,...args){const r=JSON.parse(await bridge.request(name,JSON.stringify(args)));if(!r.ok)throw Error(r.message);return r.value;}
let timer;function msg(s){$('notice').hidden=!s;$('notice').textContent=s;clearTimeout(timer);if(s)timer=setTimeout(()=>$('notice').hidden=true,9000);}
function btn(text,cls,fn){const b=el('button',cls,text);b.onclick=()=>Promise.resolve().then(()=>fn(b)).catch(e=>msg(e.message));return b;}
function art(g,kind){const i=el('img');i.alt='';i.src='封面/'+g.id+'-'+kind+'.jpg';return i;}
function nav(){
  const list=$('navgames');list.replaceChildren();
  for(const g of games){
    const b=btn('','',()=>enter(g));b.append(art(g,'card'),el('span','',g.name));list.append(b);
  }
}
async function reload(){const data=await call('library');games=data.games;recent=data.recent;scanning=data.scanning;scanError=data.scanError;nav();}
async function home(reset=false){
  if(reset){$('search').value='';filter='全部';document.querySelector('main').scrollTop=0;}
  const q=$('search').value.toLowerCase().trim(), box=$('library');box.replaceChildren();
  if(!q){const g=games.find(g=>g.id===recent[0])||games[0];const h=el('div','hero');h.append(art(g,'hero'));const copy=el('div');copy.append(el('div','en',g.en),el('h1','',g.name),el('p','summary',g.features));const acts=el('div','actions');acts.append(btn('进入游戏工作台　›','light',()=>enter(g)));copy.append(acts);h.append(copy);box.append(h);}
  const head=el('div','sectionhead');head.append(el(q?'h1':'h2','',q?'搜索结果':'我的游戏'));const filters=el('div','filters');
  for(const f of ['全部','已安装']){const title=f==='已安装'?'已安装 · '+games.filter(g=>g.path).length:f;const b=btn(title,f===filter?'active':'',()=>{filter=f;return home();});b.setAttribute('aria-pressed',String(f===filter));filters.append(b);}
  const scan=btn(scanning?'正在检测…':'重新检测','',()=>call('rescan'));scan.disabled=scanning;filters.append(scan);
  head.append(filters);box.append(head);
  if(scanError)box.append(el('p','muted',scanError));
  const grid=el('div','cards');for(const g of games.filter(g=>(filter==='全部'||g.path)&&[g.name,g.en,g.features,g.kind].join(' ').toLowerCase().includes(q))){const b=btn('','game',()=>enter(g));const cap=el('div','caption');cap.append(el('strong','',g.name),el('small','',g.kind));b.append(art(g,'card'),cap);grid.append(b);}
  box.append(grid.children.length?grid:el('p','empty',scanning&&filter==='已安装'?'正在本机查找已安装的游戏…':'没有找到匹配的游戏。'));
}
async function enter(g){await call('enter',g.id);}
async function refreshHome(){await reload();await home(true);}
$('home').onclick=()=>home(true);$('search').oninput=()=>home();
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('search').focus();$('search').select();}if(e.key==='Escape'&&$('search').value)home(true);});
new QWebChannel(qt.webChannelTransport,async channel=>{
  bridge=channel.objects.bridge;
  bridge.locationsChanged?.connect(async()=>{try{await reload();await home();}catch(e){msg(e.message);}});
  try{await refreshHome();}catch(e){msg(e.message);}
});
