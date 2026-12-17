"""JavaScript do relatório executivo (src/serving/relatorio_executivo.py), separado para o módulo Python ficar legível.

Mesmo desenho da referência `relatorio_entrada_producao.html`: os dados vêm compactados na página, cada filtro é uma
lista com busca e chips, as listas mostram só o que tem dado nos demais filtros (como os slicers do Power BI) e todos
os gráficos e KPIs são recalculados a cada mudança. Depende de `window.ALS` (src/serving/viz_als.JS_BASE); os rótulos
comuns aos 4 relatórios vêm de `window.ALS.G` (glossário único, src/serving/glossario.py, T136).
"""

JS = r"""
(function(){'use strict';
const A=window.ALS,C=A.C,G=A.G,esc=A.esc,fi=A.fmtInt,fp=A.fmtPct,ok=A.ok;
let D,N,M,LAST,I_MANTER,I_SEM_AL,I_ALTA,I_INAT,PRI_COM,CU=[];
const sel={};
const modo={serie:'mes',seg:'amostras',lab:'amostras',heat:'seg',lista:'pri',cen:'12',pp:'fam',uni:'alerta',mr:'cli'};
let ordem={k:'ord',desc:false};
const val=(k,i)=>k==='cli'?i:D.cli[k][i];
const rot=(k,v)=>k==='cli'?D.cli.nome[v]:k==='uni'?D.uni.nome[v]+' · '+D.cli.nome[D.uni.c[v]]:D.dims[k][v];
// T165: filtro Unidade = clientes que têm alguma das unidades escolhidas (CU[i]: unidades do cliente i)
const passa=(k,i)=>k==='uni'?CU[i].some(u=>sel.uni.has(u)):sel[k].has(val(k,i));
const marca=(av,k,i)=>{if(k==='uni'){for(const u of CU[i])av.uni.add(u);}else av[k].add(val(k,i));};
const curto=(s,n)=>(s.length>n?s.slice(0,n-1)+'…':s);
const soma=(a,lo,hi)=>{let t=0;for(let m=Math.max(0,lo);m<Math.min(M,hi);m++)t+=a[m];return t;};
const LIM_SEM_FAIXA=0.01;   // T118: mês em que mais de 1% do p50 do recorte não tem p10/p90 fica sem faixa
const div=(a,b)=>(ok(a)&&ok(b)&&b>0?a/b:null);
const corPa=p=>(!ok(p)?C.neutro:p<0.5?C.bad:p<0.8?C.warn:p<1?C.ok:C.navy);
const clsPa=p=>(!ok(p)?'':p<0.5?'bad':p<0.8?'warn':'ok');

// ── filtros: uma passada pelos clientes calcula a máscara e as opções disponíveis ──
function compute(){
  const keys=D.filtros.map(f=>f.key),act=keys.filter(k=>sel[k].size);
  const mask=new Uint8Array(N),av={};keys.forEach(k=>av[k]=new Set());
  for(let i=0;i<N;i++){let falhas=0,fk=null;
    for(const k of act){if(!passa(k,i)){falhas++;fk=k;if(falhas>1)break;}}
    if(falhas>1)continue;
    if(!falhas){mask[i]=1;for(const k of keys)marca(av,k,i);}else marca(av,fk,i);}
  return {mask,av,porCliente:act.some(k=>k!=='seg')};
}
const widgets={};
function buildFilters(){
  const grid=document.getElementById('filter-grid');grid.innerHTML='';
  for(const f of D.filtros){sel[f.key]=sel[f.key]||new Set();
    const g=document.createElement('div');g.className='filter-group';
    g.innerHTML=`<label class="field-label" for="flt-${f.key}-t">${esc(f.label)}</label><div class="cbx">
      <button type="button" id="flt-${f.key}-t" class="cbx-trigger" aria-haspopup="listbox" aria-expanded="false"></button>
      <div class="cbx-panel" role="listbox"><input type="text" class="cbx-search" placeholder="Buscar…">
      <div class="cbx-list"></div><div class="cbx-actions"><a data-a="todos">Selecionar visíveis</a><a data-a="limpar">Limpar</a></div></div></div>`;
    grid.appendChild(g);widgets[f.key]=makeFilter(g,f.key);}
}
const LIM_LISTA=200;
function makeFilter(root,k){
  const trig=root.querySelector('.cbx-trigger'),panel=root.querySelector('.cbx-panel');
  const busca=root.querySelector('.cbx-search'),list=root.querySelector('.cbx-list'),st=sel[k];
  const todos=()=>k==='cli'?[...Array(N).keys()]:k==='uni'?D.uni.id.map((_,i)=>i):D.dims[k].map((_,i)=>i);
  const opcoes=()=>todos().filter(v=>LAST.av[k].has(v)||st.has(v));
  const achar=q=>opcoes().filter(v=>!q||rot(k,v).toLowerCase().includes(q));
  function renderList(){const q=busca.value.toLowerCase().trim(),it=achar(q),vis=it.slice(0,LIM_LISTA);
    list.innerHTML=(vis.length?vis.map(v=>`<label class="cbx-item${LAST.av[k].has(v)?'':' unavailable'}"><input type="checkbox" value="${v}" ${st.has(v)?'checked':''}><span>${esc(rot(k,v))}</span></label>`).join(''):'<div class="empty-msg" style="padding:12px">Nenhum item</div>')
      +(it.length>vis.length?`<div class="cbx-more">Mostrando ${vis.length} de ${fi(it.length)}; digite para buscar.</div>`:'');
    list.querySelectorAll('input').forEach(cb=>cb.addEventListener('change',()=>{const v=+cb.value;if(cb.checked)st.add(v);else st.delete(v);refresh();}));}
  function renderTrigger(){const esc_=[...st];trig.classList.toggle('has-selection',esc_.length>0);
    if(!esc_.length){trig.innerHTML='<span class="cbx-placeholder">Todos</span>';return;}
    const vis=esc_.slice(0,3),extra=esc_.length-vis.length;
    trig.innerHTML=vis.map(v=>`<span class="fchip"><span class="fchip-text">${esc(rot(k,v))}</span><span class="fchip-x" data-v="${v}">×</span></span>`).join('')+(extra>0?`<span class="fchip"><span class="fchip-text">+${extra}</span></span>`:'');
    trig.querySelectorAll('.fchip-x').forEach(x=>x.addEventListener('click',ev=>{ev.stopPropagation();st.delete(+x.dataset.v);refresh();}));}
  trig.addEventListener('click',ev=>{ev.stopPropagation();
    document.querySelectorAll('.cbx-panel.open').forEach(p=>{if(p!==panel)p.classList.remove('open');});
    const aberto=panel.classList.toggle('open');trig.setAttribute('aria-expanded',aberto);
    if(aberto){busca.value='';renderList();setTimeout(()=>busca.focus(),0);}});
  panel.addEventListener('click',ev=>ev.stopPropagation());
  busca.addEventListener('input',renderList);
  root.querySelector('[data-a="todos"]').addEventListener('click',()=>{achar(busca.value.toLowerCase().trim()).slice(0,LIM_LISTA).forEach(v=>st.add(v));refresh();});
  root.querySelector('[data-a="limpar"]').addEventListener('click',()=>{st.clear();refresh();});
  return {renderList,renderTrigger,aberto:()=>panel.classList.contains('open')};
}
document.addEventListener('click',()=>document.querySelectorAll('.cbx-panel.open').forEach(p=>p.classList.remove('open')));

// ── agregação da série mensal: nível segmento (sem filtro de cliente) ou soma dos clientes filtrados ──
// faixa: sem filtro, p50 × razões calibradas no total (igual ao técnico); em recorte, soma das faixas (mais larga que a
// real) e, no mês em que parte relevante do p50 não tem p10/p90, sem faixa (NaN) em vez de largura zero (T118)
function serie(st){
  const o={r:new Float64Array(M),p10:new Float64Array(M),p50:new Float64Array(M),p90:new Float64Array(M),pot:new Float64Array(M),sem:new Uint8Array(M)};
  const semQ=new Float64Array(M);
  const add=(S,i)=>{const m=S.m[i];if(S.r[i]!=null)o.r[m]+=S.r[i];
    if(S.p50[i]!=null){o.p50[m]+=S.p50[i];
      if(S.p10[i]!=null&&S.p90[i]!=null){o.p10[m]+=S.p10[i];o.p90[m]+=S.p90[i];}
      else{o.p10[m]+=S.p50[i];o.p90[m]+=S.p50[i];semQ[m]+=Math.abs(S.p50[i]);}}
    if(S.pot[i]!=null)o.pot[m]+=S.pot[i];};
  if(!st.porCliente){const S=D.ss,f=sel.seg;for(let i=0;i<S.s.length;i++){if(f.size&&!f.has(S.s[i]))continue;add(S,i);}}
  else{const S=D.sc;for(let i=0;i<S.c.length;i++)if(st.mask[S.c[i]])add(S,i);}
  o.calibrada=!st.porCliente&&!sel.seg.size&&!!D.faixa_total;
  if(o.calibrada)for(let m=D.ic;m<M;m++){const q=D.faixa_total[Math.min(m-D.ic,D.faixa_total.length-1)];o.p10[m]=o.p50[m]*q[0];o.p90[m]=o.p50[m]*q[1];}
  else for(let m=D.ic;m<M;m++)if(semQ[m]>LIM_SEM_FAIXA*Math.abs(o.p50[m])&&semQ[m]>0){o.sem[m]=1;o.p10[m]=NaN;o.p90[m]=NaN;}
  return o;
}
// texto da faixa de uma janela de meses [lo, hi): calibrada, soma (com aviso) ou indisponível
function faixaTxt(o,lo,hi){
  hi=Math.min(M,hi);let k=-1;for(let m=lo;m<hi;m++)if(o.sem[m]){k=m;break;}
  if(k===lo)return 'sem faixa provável (o modelo não calcula cenário baixo e alto nesses meses)';
  if(k>lo)return `sem faixa provável a partir de ${A.mesAno(D.meses[k])}`;
  const t=`${fi(soma(o.p10,lo,hi))}–${fi(soma(o.p90,lo,hi))}`;
  return o.calibrada?`faixa ${t}`:`soma das faixas ${t} (mais larga que a real)`;
}
// por categoria (segmento, laboratório ou cliente): realizado 12m e previsão 12m, e % do potencial dos clientes
function porCategoria(st,k){
  const n=k==='cli'?N:D.dims[k].length,r=new Float64Array(n),p=new Float64Array(n),rr=new Float64Array(n),pp=new Float64Array(n),tem=new Uint8Array(n);
  if(k==='seg'&&!st.porCliente){const S=D.ss,f=sel.seg,ic=D.ic;
    for(let i=0;i<S.s.length;i++){const s=S.s[i];if(f.size&&!f.has(s))continue;const m=S.m[i];
      if(m>=D.j12[0]&&m<D.j12[1]&&S.r[i]!=null){r[s]+=S.r[i];tem[s]=1;}if(m>=ic&&m<ic+12&&S.p50[i]!=null){p[s]+=S.p50[i];tem[s]=1;}}}
  else for(let i=0;i<N;i++){if(!st.mask[i])continue;const c=val(k,i);r[c]+=D.cli.r12[i]||0;p[c]+=D.cli.p12[i]||0;tem[c]=1;}
  for(let i=0;i<N;i++){if(!st.mask[i])continue;const pot=D.cli.pot[i];if(pot>0){const c=val(k,i);rr[c]+=D.cli.r12[i]||0;pp[c]+=pot;tem[c]=1;}}
  const out=[];for(let c=0;c<n;c++)if(tem[c])out.push({c,nome:rot(k,c),r:r[c],p:p[c],pa:div(rr[c],pp[c])});
  return out;
}

// ── KPIs ──
// T128: números do topo pela regra do técnico: realizado nos 12 meses maduros (D.j12 = [ini, fim) em D.meses) e a
// previsão de 3 meses contra a mesma referência (D.cmp3: ritmo recente, ano anterior ou igual ao ano anterior)
function topo(o){
  const ic=D.ic,a=D.j12[0],b=D.j12[1],n3=Math.max(0,Math.min(3,M-ic));
  const p3=soma(o.p50,ic,ic+3),aa3=soma(o.r,ic-12,ic-9),r12=b-a===12?soma(o.r,a,b):null,r12a=a>=12?soma(o.r,a-12,a):null;
  const ref3=D.cmp3==='igual'?null:D.cmp3==='ritmo'?(r12!=null?r12/12*n3:null):aa3;
  return {p3,aa3,r12,r12a,ref3,p12:soma(o.p50,ic,ic+12),fim12:b>0?D.meses[b-1]:null};
}
function tile(l,v,s,cls){return `<div class="kpi"><div class="kpi-label">${esc(l)}</div><div class="kpi-value ${cls||''}">${esc(v)}</div><div class="kpi-sub">${esc(s||'')}</div></div>`;}
function renderKpis(st,o){
  const ic=D.ic,nf=Math.min(12,M-ic),cmp=(a,b,txt)=>(ok(div(a,b))?`${fp(a/b-1,true)} ${txt}`:'');
  const T=topo(o),p3=T.p3,p12=T.p12,r12=T.r12,r12a=T.r12a;
  const c3=D.cmp3==='igual'?D.rot3.igual:cmp(p3,T.ref3,D.rot3[D.cmp3]);
  let rr=0,pp=0,gap=0,nCli=0,nAcao=0,nAlta=0,nInat=0,nAl=0;const al={};
  for(let i=0;i<N;i++){if(!st.mask[i])continue;nCli++;const pr=D.cli.pri[i];if(PRI_COM.has(pr))nAcao++;if(pr===I_ALTA)nAlta++;if(pr===I_INAT)nInat++;
    if(D.cli.alerta[i]!==I_SEM_AL){nAl++;const a=D.dims.alerta[D.cli.alerta[i]];al[a]=(al[a]||0)+1;}
    if(D.cli.pot[i]>0){const r=D.cli.r12[i]||0;rr+=r;pp+=D.cli.pot[i];gap+=Math.max(0,D.cli.pot[i]-r);}}
  const pa=div(rr,pp);
  document.getElementById('kpis').innerHTML=[
    tile('Previsão próximos 3 meses',fi(p3),faixaTxt(o,ic,ic+3)+(c3?' · '+c3:'')),
    tile(`Previsão próximos ${nf} meses`,fi(p12),faixaTxt(o,ic,ic+12)+(nf===12&&cmp(p12,r12,'vs últimos 12 meses')?' · '+cmp(p12,r12,'vs últimos 12 meses'):'')),
    tile('Realizado últimos 12 meses',fi(r12),[T.fim12?`amostras até ${A.mesAno(T.fim12)}`:'amostras',cmp(r12,r12a,'vs 12 meses anteriores')].filter(x=>x).join(' · ')),
    tile(G.pct_pot_longo,fp(pa),pp?`potencial ${fi(pp)}/ano · ${fi(gap)} não capturadas nos clientes abaixo do potencial`:'sem potencial calculado',clsPa(pa)),
    tile('Clientes',fi(nCli),`${fi(nAlta)} prioritários · ${fi(nAcao)} com ação · ${fi(nInat)} inativos`),
    tile('Clientes com alerta',fi(nAl),Object.entries(al).map(([a,n])=>`${fi(n)} ${a.toLowerCase()}`).join(' · ')||'nenhum',nAl?'warn':''),
  ].join('');
}

// ── série mensal ──
function triKey(iso){const q=Math.floor((+iso.slice(5,7)-1)/3);return iso.slice(0,4)+'-'+String(q*3+1).padStart(2,'0')+'-01';}
function triRot(iso){return (Math.floor((+iso.slice(5,7)-1)/3)+1)+'º tri/'+iso.slice(2,4);}
function renderSerie(st,o){
  const g=modo.serie,ic=D.ic,lo=g==='mes'?Math.max(0,ic-24):0,key=m=>(g==='mes'?D.meses[m]:triKey(D.meses[m]));
  const rotK=k=>(g==='mes'?A.mesAno(k):triRot(k));
  const H=new Map(),P=new Map(),POT=new Map(),nul=v=>(ok(v)?v:null);
  for(let m=lo;m<M;m++){const k=key(m);
    if(m<ic){const h=H.get(k)||{v:0,n:0};h.v+=o.r[m];h.n++;H.set(k,h);}
    else{const p=P.get(k)||{p50:0,p10:0,p90:0,n:0};p.p50+=o.p50[m];p.p10+=o.p10[m];p.p90+=o.p90[m];p.n++;P.set(k,p);}
    POT.set(k,(POT.get(k)||0)+o.pot[m]);}
  for(const [k,p] of P){const h=H.get(k);if(h){p.p50+=h.v;p.p10+=h.v;p.p90+=h.v;H.delete(k);}}   // trimestre do corte: realizado + previsto
  const precisa=g==='mes'?1:3,hk=[...H.keys()].filter(k=>H.get(k).n>=precisa).sort(),pk=[...P.keys()].sort();
  const tr=[];
  if(pk.length){
    tr.push({type:'scatter',mode:'lines',x:pk,y:pk.map(k=>nul(P.get(k).p90)),line:{width:0},showlegend:false,hoverinfo:'skip'});
    tr.push({type:'scatter',mode:'lines',x:pk,y:pk.map(k=>nul(P.get(k).p10)),name:G.faixa,fill:'tonexty',fillcolor:C.faixa,line:{width:0},hoverinfo:'skip'});}
  tr.push({type:'scatter',mode:'lines+markers',name:'realizado',x:hk,y:hk.map(k=>H.get(k).v),line:{color:C.real,width:2.4},marker:{size:5},
    customdata:hk.map(k=>rotK(k)),hovertemplate:'<b>realizado</b><br>%{customdata}: %{y:,.0f}<extra></extra>'});
  if(pk.length){const x=[...pk],y=pk.map(k=>P.get(k).p50),cd=pk.map(k=>{const p=P.get(k);return `${rotK(k)}: ${fi(p.p50)} `+(ok(p.p10)?`(faixa ${fi(p.p10)}–${fi(p.p90)})`:'(sem faixa provável)');});
    if(hk.length){const u=hk[hk.length-1];x.unshift(u);y.unshift(H.get(u).v);cd.unshift(`${rotK(u)}: ${fi(H.get(u).v)} (realizado)`);}
    tr.push({type:'scatter',mode:'lines+markers',name:'previsão',x,y,customdata:cd,line:{color:C.prev,width:2.4,dash:'dash'},marker:{size:5},
      hovertemplate:'<b>previsão</b><br>%{customdata}<extra></extra>'});}
  const kp=[...hk,...pk];
  if(kp.some(k=>POT.get(k)>0))tr.push({type:'scatter',mode:'lines',name:'potencial',x:kp,y:kp.map(k=>POT.get(k)),visible:'legendonly',
    line:{color:C.pot,width:1.6,dash:'dot'},customdata:kp.map(k=>rotK(k)),hovertemplate:'<b>potencial</b><br>%{customdata}: %{y:,.0f}<extra></extra>'});
  const shapes=pk.length?[{type:'line',xref:'x',yref:'paper',x0:pk[0],x1:pk[0],y0:0,y1:1,line:{color:C.neutro,width:1,dash:'dot'}}]:[];
  A.draw('g-serie',hk.length||pk.length?tr:[],A.layout({height:360,margin:{l:70,r:20,t:10,b:40},shapes,
    xaxis:{type:'date',tickformat:g==='mes'?'%b/%y':'%b/%y',hoverformat:'%b/%Y'},yaxis:{title:{text:'amostras'}},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}));
  document.getElementById('g-serie-nota').textContent=(st.porCliente?'Soma dos clientes filtrados (com filtro de laboratório, classe, porte, alerta, ação ou cliente, vale a previsão de cada cliente). ':'Total dos segmentos selecionados (modelo adotado no nível segmento, o mesmo do relatório técnico). ')
    +'Linha azul: realizado. Tracejado laranja: previsão. Área laranja: '+G.faixa+' ('+(o.calibrada?'ajustada no total pelo '+G.teste
      :'soma das faixas '+(st.porCliente?'dos clientes':'dos segmentos')+': as faixas não se somam, então a área fica mais larga que a real')
    +').'+(o.sem.some(v=>v)?' Meses sem cenário baixo e alto ficam sem faixa.':'')+' O potencial aparece ao clicar na legenda: sem filtro de cliente é o potencial por segmento (anual ÷ 12, constante); com filtro de cliente é a soma dos clientes, que entram só a partir do primeiro mês de cada cliente, por isso começa mais baixo.';
}

// ── barras horizontais por categoria ──
function barras(id,lista,k){
  const m=modo[k],h=Math.max(260,(m==='pa'?22:34)*lista.length+90);
  if(m==='pa'){const l=lista.filter(x=>ok(x.pa)).sort((a,b)=>b.pa-a.pa).slice(0,40).reverse(),y=l.map(x=>curto(x.nome,40));
    A.draw(id,l.length?[{type:'bar',orientation:'h',y,x:l.map(x=>x.pa),marker:{color:l.map(x=>corPa(x.pa))},text:l.map(x=>fp(x.pa)),textposition:'outside',cliponaxis:false,
      customdata:l.map(x=>x.nome),hovertemplate:'<b>%{customdata}</b><br>'+G.pct_pot+': %{x:.0%}<extra></extra>'}]:[],
      A.layout({height:Math.max(260,22*l.length+90),showlegend:false,margin:{l:10,r:50,t:10,b:40},
      xaxis:{tickformat:'.0%',gridcolor:C.grade,rangemode:'tozero'},yaxis:{automargin:true,tickformat:'',rangemode:'normal'},
      shapes:[{type:'line',xref:'x',yref:'paper',x0:1,x1:1,y0:0,y1:1,line:{color:C.neutro,width:1,dash:'dot'}}]}),'Sem potencial calculado para os filtros selecionados.');
    return;}
  const l=lista.sort((a,b)=>b.r-a.r||b.p-a.p).slice(0,25).reverse(),y=l.map(x=>curto(x.nome,40)),cd=l.map(x=>x.nome);
  const hv=n=>`<b>%{customdata}</b><br>${n}: %{x:,.0f}<extra></extra>`;
  A.draw(id,l.length?[{type:'bar',orientation:'h',name:'realizado 12 meses',y,x:l.map(x=>x.r),customdata:cd,marker:{color:C.real},hovertemplate:hv('realizado 12 meses')},
    {type:'bar',orientation:'h',name:'previsão 12 meses',y,x:l.map(x=>x.p),customdata:cd,marker:{color:C.prev},hovertemplate:hv('previsão 12 meses')}]:[],
    A.layout({height:Math.max(260,34*l.length+90),barmode:'group',bargap:0.25,margin:{l:10,r:20,t:10,b:40},
    xaxis:{gridcolor:C.grade,separatethousands:true,tickformat:',d'},yaxis:{automargin:true,tickformat:'',rangemode:'normal'},
    legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}));
}

// ── mapa de calor: linhas = segmento, laboratório ou cliente; colunas = meses (realizado | previsão) ──
const MAX_LINHAS=40;
function renderHeat(st){
  const k=modo.heat,ic=D.ic,lo=Math.max(0,ic-24),hi=Math.min(M,ic+12),rows=new Map();
  const linha=c=>{let a=rows.get(c);if(!a)rows.set(c,a=new Float64Array(M));return a;};
  if(k==='seg'&&!st.porCliente){const S=D.ss,f=sel.seg;for(let i=0;i<S.s.length;i++){if(f.size&&!f.has(S.s[i]))continue;const m=S.m[i];
    const v=m<ic?S.r[i]:S.p50[i];if(v)linha(S.s[i])[m]+=v;}}
  else{const S=D.sc;for(let i=0;i<S.c.length;i++){const c=S.c[i];if(!st.mask[c])continue;const m=S.m[i],v=m<ic?S.r[i]:S.p50[i];if(v)linha(val(k,c))[m]+=v;}}
  const lst=[...rows].map(([c,a])=>({c,a,t:soma(a,ic-12,ic)})).sort((x,y)=>y.t-x.t),vis=lst.slice(0,MAX_LINHAS);
  const x=[];for(let m=lo;m<hi;m++)x.push(D.meses[m]);
  const nomes=vis.map(r=>rot(k,r.c)),y=nomes.map(s=>curto(s,34));
  const cd=vis.map(r=>x.map((_,j)=>(lo+j<ic?'realizado':'previsão')+' · '+A.mesAno(x[j])));
  document.getElementById('g-heat-nota').textContent='Uma linha por item, do maior realizado em 12 meses para o menor; uma coluna por mês. À esquerda da linha tracejada, realizado; à direita, previsão. Quanto mais escura a célula, mais amostras.'
    +(lst.length>MAX_LINHAS?` Mostrando os ${MAX_LINHAS} maiores de ${fi(lst.length)}; para ver outros, use os filtros.`:'');
  if(!vis.length){A.draw('g-heat',[],{});return;}
  A.draw('g-heat',[{type:'heatmap',x,y,z:vis.map(r=>x.map((_,j)=>r.a[lo+j]||null)),customdata:cd,colorscale:C.heat,zmin:0,xgap:1,ygap:1,hoverongaps:false,
      colorbar:{orientation:'h',x:0,xanchor:'left',y:1.01,yanchor:'bottom',len:0.3,thickness:10,tickformat:',d',outlinewidth:0,tickfont:{size:10}},
      hovertemplate:'<b>%{y}</b><br>%{customdata}: %{z:,.0f}<extra></extra>'},
    {type:'bar',orientation:'h',x:vis.map(r=>r.t),y,xaxis:'x2',marker:{color:C.pot},text:vis.map(r=>fi(r.t)),textposition:'outside',cliponaxis:false,textfont:{size:10},
      customdata:nomes,hovertemplate:'<b>%{customdata}</b><br>realizado 12 meses: %{x:,.0f}<extra></extra>'}],
    A.layout({height:Math.max(260,vis.length*20+110),showlegend:false,margin:{l:10,r:60,t:50,b:40},
      xaxis:{type:'date',tickformat:'%b/%y',domain:[0,0.84],showgrid:false},
      xaxis2:{domain:[0.87,1],showticklabels:false,showgrid:false,zeroline:false,title:{text:'12 meses'}},
      yaxis:{autorange:'reversed',automargin:true,showgrid:false,tickfont:{size:11},tickformat:'',rangemode:'normal'},
      shapes:ic<M?[{type:'line',xref:'x',yref:'paper',x0:D.meses[ic],x1:D.meses[ic],y0:0,y1:1,line:{color:'#1A1A1A',width:1.5,dash:'dash'}}]:[]}));
}

// ── potencial e % do potencial atingido ──
function renderPotencial(st){
  const F=[['abaixo de 50%',0,0.5,C.bad],['50% a 80%',0.5,0.8,C.warn],['80% a 100%',0.8,1,C.ok],['acima de 100%',1,Infinity,C.navy]];
  const n=[0,0,0,0],gap=[0,0,0,0],lst=[];
  for(let i=0;i<N;i++){if(!st.mask[i])continue;const pot=D.cli.pot[i];if(!(pot>0))continue;const r=D.cli.r12[i]||0,pa=r/pot;
    const j=F.findIndex(f=>pa>=f[1]&&pa<f[2]);n[j]++;gap[j]+=Math.max(0,pot-r);if(pot>r)lst.push({i,r,g:pot-r,pa});}
  const tot=n.reduce((a,b)=>a+b,0);
  A.draw('g-faixas',tot?[{type:'bar',x:F.map(f=>f[0]),y:n,marker:{color:F.map(f=>f[3])},text:n.map(v=>`${fi(v)} (${fp(v/tot)})`),textposition:'outside',cliponaxis:false,
    customdata:gap.map(fi),hovertemplate:'%{x}: %{y:,.0f} clientes<br>potencial não capturado: %{customdata}<extra></extra>'}]:[],
    A.layout({height:300,showlegend:false,margin:{l:60,r:20,t:24,b:40},yaxis:{title:{text:'clientes'}}}),'Sem potencial calculado para os filtros selecionados.');
  document.getElementById('g-faixas-nota').textContent=G.pct_pot_longo+' = realizado de 12 meses ÷ potencial anual da frota do cliente. Abaixo de 50%: oportunidade comercial. Acima de 100%: o cliente já coleta mais que a '+G.referencia+'.';
  const top=lst.sort((a,b)=>b.g-a.g).slice(0,15).reverse(),y=top.map(x=>curto(D.cli.nome[x.i],40)),cd=top.map(x=>`${D.cli.nome[x.i]} · ${G.pct_pot} ${fp(x.pa)}`);
  A.draw('g-naocap',top.length?[{type:'bar',orientation:'h',name:'realizado 12 meses',y,x:top.map(x=>x.r),customdata:cd,marker:{color:C.real},hovertemplate:'<b>%{customdata}</b><br>realizado: %{x:,.0f}<extra></extra>'},
    {type:'bar',orientation:'h',name:'não capturado',y,x:top.map(x=>x.g),customdata:cd,marker:{color:C.claro},hovertemplate:'<b>%{customdata}</b><br>não capturado: %{x:,.0f}<extra></extra>'}]:[],
    A.layout({height:Math.max(260,26*top.length+90),barmode:'stack',margin:{l:10,r:20,t:10,b:40},
      xaxis:{gridcolor:C.grade,separatethousands:true,tickformat:',d'},yaxis:{automargin:true,tickformat:'',rangemode:'normal'},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}),'Nenhum cliente abaixo do potencial nos filtros selecionados.');
  document.getElementById('g-naocap-nota').textContent='Os 15 clientes com mais amostras por ano entre o potencial da frota e o que coletam hoje (barra inteira = potencial anual).';
}

// ── clientes para agir ──
const COLS=[['ord','#',1],['nome','Cliente'],['seg','Segmento'],['lab','Laboratório'],['classe','Classe (S360)'],['alerta','Alerta'],['pri','Prioridade'],['acao','Ação sugerida'],['jogo','Em jogo/ano',1],
  ['r12','Realizado 12m',1],['v12','Var. 12m',1],['p3','Previsão 3m',1],['v3','vs ano ant.',1],['pa',G.pct_pot,1],['expl','Explicação']];
function renderClientes(st){
  const I_ACAO_INAT=D.dims.acao.findIndex(a=>a.startsWith('Inativo'));
  const cont=new Map();for(let i=0;i<N;i++)if(st.mask[i])cont.set(D.cli.acao[i],(cont.get(D.cli.acao[i])||0)+1);
  const ac=[...cont].sort((a,b)=>a[1]-b[1]);
  A.draw('g-acoes',ac.length?[{type:'bar',orientation:'h',y:ac.map(([a])=>curto(D.dims.acao[a],60)),x:ac.map(([,n])=>n),customdata:ac.map(([a])=>D.dims.acao[a]),
    marker:{color:ac.map(([a])=>a===I_MANTER||a===I_ACAO_INAT?C.neutro:C.navy)},text:ac.map(([,n])=>fi(n)),textposition:'outside',cliponaxis:false,
    hovertemplate:'<b>%{customdata}</b><br>%{x:,.0f} clientes<extra></extra>'}]:[],
    A.layout({height:Math.max(220,30*ac.length+80),showlegend:false,margin:{l:10,r:50,t:10,b:40},xaxis:{gridcolor:C.grade},yaxis:{automargin:true,tickformat:'',rangemode:'normal'}}));
  document.getElementById('g-acoes-nota').textContent='Uma ação por cliente, pela primeira regra que vale: inativo (sem amostra em 12 meses, fora da lista de contato), sem envio, queda acima de 20%, parado há mais de 6 meses, zerado há 3 meses depois de volume, queda de mais de 30% em 12 meses, abaixo de 50% do potencial, previsão abaixo do ano anterior; senão, manter acompanhamento.';
  const linhas=[];for(let i=0;i<N;i++){if(!st.mask[i])continue;const pr=D.cli.pri[i];if(modo.lista==='pri'&&pr!==I_ALTA)continue;if(modo.lista==='acao'&&!PRI_COM.has(pr))continue;
    const c=D.cli;linhas.push({i,ord:c.ord[i],pri:D.dims.pri[pr],jogo:c.jogo[i],nome:c.nome[i],seg:D.dims.seg[c.seg[i]],lab:D.dims.lab[c.lab[i]],classe:D.dims.classe[c.classe[i]],alerta:D.dims.alerta[c.alerta[i]],
      acao:D.dims.acao[c.acao[i]],r12:c.r12[i],v12:div(c.r12[i],c.r12a[i])!=null?c.r12[i]/c.r12a[i]-1:null,p3:c.p3[i],
      v3:div(c.p3[i],c.aa3[i])!=null?c.p3[i]/c.aa3[i]-1:null,pa:div(c.r12[i],c.pot[i]),expl:c.expl[i]});}
  const k=ordem.k,s=ordem.desc?-1:1;
  linhas.sort((a,b)=>{const x=a[k],y=b[k];if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return -1;return (typeof x==='string'?x.localeCompare(y,'pt-BR'):x-y)*s;});
  const vis=linhas.slice(0,100);
  const fmt=(c,v)=>(c==='r12'||c==='p3'||c==='jogo'||c==='ord'?(v==null?'':fi(v)):c==='v12'||c==='v3'?fp(v,true):c==='pa'?fp(v):esc(v));
  const cab=COLS.map(([c,t,n])=>`<th class="sort${n?' r':''}${c===k?' on':''}" data-k="${c}">${esc(t)}${c===k?(ordem.desc?' ▾':' ▴'):''}</th>`).join('');
  const corpo=vis.map(l=>'<tr>'+COLS.map(([c,,n])=>`<td class="${n?'r':''}${c==='expl'?' expl':''}">${fmt(c,l[c])}</td>`).join('')+'</tr>').join('');
  const el=document.getElementById('lista');
  el.innerHTML=vis.length?`<table><thead><tr>${cab}</tr></thead><tbody>${corpo}</tbody></table>`:'<div class="empty-msg">Nenhum cliente para os filtros selecionados.</div>';
  el.querySelectorAll('th.sort').forEach(th=>th.addEventListener('click',()=>{const c=th.dataset.k;ordem=ordem.k===c?{k:c,desc:!ordem.desc}:{k:c,desc:true};renderClientes(LAST);}));
  document.getElementById('lista-nota').textContent=`${fi(linhas.length)} clientes. Prioridade pelas amostras/ano em jogo: alta = os que somam 80% das amostras em jogo e todo alerta do mês; média = até 95%; inativos (12 meses sem amostra) ficam fora`+(linhas.length>vis.length?`; mostrando os ${vis.length} primeiros pela ordem escolhida (clique no título da coluna para ordenar).`:'. Clique no título da coluna para ordenar.');
}

// ── mês corrente (leitura diária) ──
function renderDia(st){
  if(!D.dia)return;const d=D.dia,t={r:0,p10:0,p50:0,p90:0,esp:0,proj:0},porSeg=new Map();
  const add=(o,R,i)=>{for(const c of ['r','p10','p50','p90','esp','proj'])o[c]+=R[c][i]||0;};
  const seg=c=>{let o=porSeg.get(c);if(!o)porSeg.set(c,o={r:0,p10:0,p50:0,p90:0,esp:0,proj:0});return o;};
  if(!st.porCliente){const R=d.seg;for(let i=0;i<R.s.length;i++){if(sel.seg.size&&!sel.seg.has(R.s[i]))continue;add(seg(R.s[i]),R,i);if(sel.seg.size)add(t,R,i);}
    if(!sel.seg.size&&d.tot)add(t,d.tot,0);}
  else{const R=d.cli;for(let i=0;i<R.c.length;i++){const c=R.c[i];if(!st.mask[c])continue;add(t,R,i);add(seg(D.cli.seg[c]),R,i);}}
  const sit=d.semproj?['o mês ainda está chegando: fecha acima de '+fi(t.r)+'; aguardar as próximas leituras','']
    :t.p50?(t.proj<t.p10?['abaixo da faixa','bad']:t.proj>t.p90?['acima da faixa','warn']:['dentro da faixa','ok']):['sem previsão',''];
  document.getElementById('kpis-dia').innerHTML=[
    tile('Realizado no mês',fi(t.r),`até ${A.fmtData(d.leitura)} (${d.dias} de ${d.ndias} dias)`),
    tile('Esperado até a leitura',fi(t.esp),t.esp?`ritmo ${fp(t.r/t.esp)} do esperado`:''),
    tile('% da previsão do mês',fp(div(t.r,t.p50)),`previsão ${fi(t.p50)} (faixa ${fi(t.p10)}–${fi(t.p90)})`),
    tile('Projeção do fechamento',d.semproj?'aguardar':fi(t.proj),sit[0],sit[1])].join('');
  const l=[...porSeg].map(([c,o])=>({nome:D.dims.seg[c],...o,rt:div(o.r,o.esp)})).filter(x=>ok(x.rt)).sort((a,b)=>a.rt-b.rt);
  const cor=v=>(v<0.8?C.bad:v<=1.2?C.ok:C.navy);
  A.draw('g-dia',l.length?[{type:'bar',orientation:'h',y:l.map(x=>curto(x.nome,40)),x:l.map(x=>x.rt),marker:{color:l.map(x=>cor(x.rt))},text:l.map(x=>fp(x.rt)),
    textposition:'outside',cliponaxis:false,customdata:l.map(x=>`${x.nome}<br>realizado ${fi(x.r)} · esperado ${fi(x.esp)} · previsão do mês ${fi(x.p50)}`),
    hovertemplate:'%{customdata}<extra></extra>'}]:[],A.layout({height:Math.max(240,28*l.length+90),showlegend:false,margin:{l:10,r:50,t:10,b:40},
    xaxis:{tickformat:'.0%',gridcolor:C.grade,rangemode:'tozero'},yaxis:{automargin:true,tickformat:'',rangemode:'normal'},
    shapes:[{type:'line',xref:'x',yref:'paper',x0:1,x1:1,y0:0,y1:1,line:{color:C.neutro,width:1,dash:'dot'}}]}),'Sem leitura diária para os filtros selecionados.');
  document.getElementById('g-dia-nota').textContent=`Ritmo = realizado do mês ÷ o que já devia ter chegado até ${A.fmtData(d.leitura)} pela previsão, descontado o atraso normal entre coleta e entrada no laboratório (100% = no ritmo). Vermelho: mais de 20% abaixo.`;
}

// ── cenários ──
function renderCen(){
  if(!D.cen)return;const um=sel.seg.size===1?D.dims.seg[[...sel.seg][0]]:'total',h=+modo.cen;
  const r=D.cen.filter(x=>x[0]===um&&x[1]===h),tipos=[['frota','frota (equipamentos ativos)',C.navy],['coletas','coletas por equipamento',C.prev]];
  const xs=[...new Set(r.map(x=>x[3]))].sort((a,b)=>a-b),lab=v=>fp(v,true);
  const tr=tipos.map(([t,n,c])=>{const m=new Map(r.filter(x=>x[2]===t).map(x=>[x[3],x]));return {type:'bar',name:n,x:xs.map(lab),y:xs.map(v=>(m.get(v)||[])[6]),marker:{color:c},
    customdata:xs.map(v=>{const q=m.get(v);return q?`base ${fi(q[4])} → cenário ${fi(q[5])}`+(ok(q[7])?` · faturamento ${q[7]>0?'+':''}R$ ${fi(q[7])}`:''):'';}),
    hovertemplate:'<b>%{fullData.name} %{x}</b><br>%{y:+,.0f} amostras<br>%{customdata}<extra></extra>'};}).filter(t=>t.y.some(v=>v!=null));
  A.draw('g-cen',tr,A.layout({height:340,barmode:'group',margin:{l:70,r:20,t:10,b:40},yaxis:{title:{text:'amostras a mais ou a menos'},rangemode:'normal'},
    xaxis:{title:{text:'variação aplicada'}},legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom'}}),'Sem cenário pré-calculado para essa seleção.');
  document.getElementById('g-cen-nota').textContent=`Mostrando ${um==='total'?'o total':'o segmento '+um} em ${h} meses. Os cenários existem para o total e por segmento: selecione um único segmento para vê-lo; filtros de país, laboratório e cliente não se aplicam aqui.`;
}

// T151: clientes perdidos e em risco alto por segmento, só dos clientes que passam nos filtros (mesma conta do técnico:
// perdidas = realizado do ano anterior dos perdidos; % = perdidas ÷ realizado do ano anterior de todos do segmento)
function renderChurn(st){
  const K=D.churn.codigos,R=D.churn.rotulos,n=D.dims.seg.length,z=()=>new Float64Array(n);
  const cli=z(),per=z(),risco=z(),perd=z(),ant=z(),sem=z(),saz=z();
  for(let i=0;i<N;i++){if(!st.mask[i])continue;const s=D.cli.seg[i],c=D.cli.ch[i];cli[s]++;ant[s]+=D.cli.ch_ant[i]||0;
    if(c===K.perdido){per[s]++;perd[s]+=D.cli.ch_perd[i]||0;}else if(c===K.risco_alto)risco[s]++;
    else if(c===K.sem_primeiro_envio)sem[s]++;else if(c===K.sazonal)saz[s]++;}
  const lin=[];for(let s=0;s<n;s++)if(cli[s])lin.push({nome:D.dims.seg[s],cli:cli[s],per:per[s],risco:risco[s],perd:perd[s],pct:div(perd[s],ant[s]),sem:sem[s],saz:saz[s]});
  lin.sort((a,b)=>b.perd-a.perd||b.per-a.per||a.nome.localeCompare(b.nome,'pt-BR'));
  const tot=lin.reduce((t,l)=>({cli:t.cli+l.cli,per:t.per+l.per,risco:t.risco+l.risco,perd:t.perd+l.perd,sem:t.sem+l.sem,saz:t.saz+l.saz}),{cli:0,per:0,risco:0,perd:0,sem:0,saz:0});
  const ate=[...Array(n).keys()].reduce((t,s)=>t+(cli[s]?ant[s]:0),0);
  const row=(a,b,c,d,e,f,g,h)=>`<tr><td>${esc(a)}</td><td class="r">${b}</td><td class="r">${c}</td><td class="r">${d}</td><td class="r">${e}</td><td class="r">${f}</td><td class="r">${g}</td><td class="r">${h}</td></tr>`;
  const cab=['Segmento','Clientes',R.perdidos,R.risco_alto,R.perdidas_ano,R.pct_seg,R.sem_envio,R.sazonal].map((t,i)=>`<th class="${i?'r':''}">${esc(t)}</th>`).join('');
  const corpo=lin.map(l=>row(l.nome,fi(l.cli),fi(l.per),fi(l.risco),fi(l.perd),l.pct==null?'':fp(l.pct),fi(l.sem),fi(l.saz))).join('')
    +(lin.length>1?row('Total',fi(tot.cli),fi(tot.per),fi(tot.risco),fi(tot.perd),div(tot.perd,ate)==null?'':fp(tot.perd/ate),fi(tot.sem),fi(tot.saz)):'');
  document.getElementById('g-churn').innerHTML=lin.length?`<div class="scroll"><table><thead><tr>${cab}</tr></thead><tbody>${corpo}</tbody></table></div>`:'<div class="empty-msg">Nenhum cliente para os filtros selecionados.</div>';
  document.getElementById('g-churn-nota').textContent=D.churn.nota;
}

// T152: perda progressiva (família → equipamento → compartimento). As linhas vêm somadas por segmento; aqui só os
// segmentos do filtro entram (os demais filtros não se aplicam: a tabela não tem cliente). Total pela linha do segmento
// (um equipamento tem vários tipos de compartimento, então a soma das linhas de compartimento repetiria equipamentos).
function renderPerdaProg(st){
  if(!D.pp)return;const P=D.pp,R=P.rotulos,f=sel.seg,K=['eq','cad','col','cor','par','cc','red','cp','pau'];
  const somar=(B,porSeg)=>{const ag=new Map();for(let i=0;i<B.s.length;i++){if(f.size&&!f.has(B.s[i]))continue;
    const k=porSeg?D.dims.seg[B.s[i]]:B.k[i];let a=ag.get(k);if(!a){a={k};K.forEach(c=>a[c]=0);ag.set(k,a);}
    K.forEach(c=>a[c]+=B[c][i]||0);}return [...ag.values()];};
  const md=modo.pp,lin=somar(md==='comp'?P.comp:md==='seg'?P.seg:P.fam,md==='seg')
    .sort((a,b)=>(b.par+b.cor)-(a.par+a.cor)||b.cc-a.cc||b.eq-a.eq||String(a.k).localeCompare(String(b.k),'pt-BR'));
  const tot={k:'Total'};K.forEach(c=>tot[c]=0);somar(P.seg,true).forEach(a=>K.forEach(c=>tot[c]+=a[c]));
  const pau=tot.pau>0,vis=md==='seg'?lin:lin.slice(0,P.top);
  const cols=[md==='comp'?R.compartimento:md==='seg'?R.segmento:R.familia,R.equip,R.aderencia,R.equip_corte,R.equip_parados,R.comp_cortados,R.cli_reduzindo,R.cli_parados].concat(pau?[R.pausa]:[]);
  const row=(a,b)=>`<tr${b?' class="tot"':''}><td>${esc(String(a.k))}</td><td class="r">${fi(a.eq)}</td><td class="r">${a.cad?fp(a.col/a.cad):''}</td><td class="r">${fi(a.cor)}</td><td class="r">${fi(a.par)}</td><td class="r">${fi(a.cc)}</td><td class="r">${fi(a.red)}</td><td class="r">${fi(a.cp)}</td>${pau?`<td class="r">${fi(a.pau)}</td>`:''}</tr>`;
  const cab=cols.map((t,i)=>`<th class="${i?'r':''}">${esc(t)}</th>`).join('');
  document.getElementById('g-pp').innerHTML=lin.length?`<div class="scroll"><table><thead><tr>${cab}</tr></thead><tbody>${vis.map(a=>row(a,false)).join('')}${row(tot,true)}</tbody></table></div>`:'<div class="empty-msg">Nenhum equipamento para o segmento selecionado.</div>';
  document.getElementById('g-pp-nota').textContent=(md!=='seg'&&lin.length>P.top?`Os ${P.top} com mais equipamentos parados ou com compartimento cortado. `:'')+P.nota;
}

// ── T165: resultado (KPIs fixos), unidades do cliente e máquinas a reativar ──
const fKr=(v,un)=>v==null?'sem dado ainda':un==='%'?fp(v):fi(v);
function renderKr(){
  if(!D.kr)return;
  document.getElementById('kpis-kr').innerHTML=D.kr.map(k=>{
    const sub=[k.meta!=null?'meta '+fKr(k.meta,k.un):'',k.base!=null?'linha de base '+fKr(k.base,k.un):'',k.sent==='maior'?'quanto maior, melhor':'quanto menor, melhor'].filter(Boolean).join(' · ');
    const cls=k.meta!=null&&k.v!=null?((k.sent==='maior'?k.v>=k.meta:k.v<=k.meta)?'ok':'warn'):'';
    return tile(k.rot,fKr(k.v,k.un)+(k.un!=='%'&&k.v!=null?' '+k.un:''),sub,cls);}).join('');
  document.getElementById('kr-nota').textContent=`Números do corte de ${A.fmtData(D.kr_corte)} para comparar mês a mês (o primeiro corte é a linha de base). Não mudam com os filtros.`;
}
function uniVisivel(u){return LAST.mask[D.uni.c[u]]&&(!sel.uni||!sel.uni.size||sel.uni.has(u));}
function renderUni(st){
  if(!D.uni)return;const U=D.uni,nU=new Map();
  for(let u=0;u<U.id.length;u++)if(U.tab[u])nU.set(U.c[u],(nU.get(U.c[u])||0)+1);
  const lin=[];let par=0,que=0,multi=new Set();
  for(let u=0;u<U.id.length;u++){if(!U.tab[u]||!uniVisivel(u))continue;const c=U.c[u],n=nU.get(c)||0;
    if(U.al[u]===1)par++;if(U.al[u]===2)que++;if(n>1)multi.add(c);
    const esc_u=sel.uni&&sel.uni.size;if(!esc_u&&modo.uni==='alerta'&&!U.al[u])continue;if(!esc_u&&modo.uni==='multi'&&n<2)continue;
    lin.push({u,cli:D.cli.nome[c],uni:U.nome[u],lab:U.nome_lab[u],a12:U.a12[u],var:div(U.a12[u],U.a12a[u])!=null?U.a12[u]/U.a12a[u]-1:null,
      part:U.part[u],prev:U.prev[u],msc:U.msc[u],al:U.rot_al[U.al[u]],o:U.al[u]?0:1});}
  lin.sort((a,b)=>a.o-b.o||(b.a12||0)-(a.a12||0));
  const tot=[...Array(U.id.length).keys()].filter(u=>U.tab[u]&&uniVisivel(u)).length;
  document.getElementById('kpis-uni').innerHTML=[tile('Unidades',fi(tot),'com coleta nos últimos 24 meses'),
    tile('Clientes com mais de uma unidade',fi(multi.size),''),tile('Unidades paradas',fi(par),'cliente segue coletando',par?'warn':''),
    tile('Unidades com queda acima de 20%',fi(que),'12 meses contra os 12 anteriores',que?'warn':'')].join('');
  const vis=lin.slice(0,150),cols=[['cli','Cliente'],['uni','Unidade'],['lab','Laboratório'],['a12','Amostras 12 meses',1],['var','Variação',1],['part','Parte do cliente',1],['prev','Previsão 12 meses',1],['msc','Meses sem coleta',1],['al','Alerta']];
  const fmt=(c,v)=>c==='var'?fp(v,true):c==='part'?fp(v):(c==='a12'||c==='prev'||c==='msc')?(v==null?'':fi(v)):esc(v||'');
  document.getElementById('uni-lista').innerHTML=vis.length?'<table><thead><tr>'+cols.map(([,t,n])=>`<th class="${n?'r':''}">${esc(t)}</th>`).join('')+'</tr></thead><tbody>'
    +vis.map(l=>'<tr>'+cols.map(([c,,n])=>`<td class="${n?'r':''}">${fmt(c,l[c])}</td>`).join('')+'</tr>').join('')+'</tbody></table>':'<div class="empty-msg">Nenhuma unidade para os filtros selecionados.</div>';
  document.getElementById('uni-nota').textContent=`${fi(lin.length)} unidades`+(lin.length>vis.length?` (mostrando ${vis.length}, primeiro as com alerta e as de maior volume)`:'')+'. '+U.nota;
}
function renderMr(st){
  if(!D.mr)return;const R=D.mr,md=modo.mr,ag=new Map();let n=0,aa=0,rev=0;const cl=new Set();
  for(let i=0;i<R.c.length;i++){const c=R.c[i],u=R.u[i];if(!st.mask[c])continue;if(sel.uni&&sel.uni.size&&!(u>=0&&sel.uni.has(u)))continue;
    n+=R.n[i];aa+=R.aa[i]||0;if(R.rev[i])rev+=R.n[i];cl.add(c);
    const k=md==='seg'?'s'+D.cli.seg[c]:md==='uni'?'u'+i:'c'+c;let a=ag.get(k);
    if(!a){a={k:md==='seg'?D.dims.seg[D.cli.seg[c]]:D.cli.nome[c],uni:md==='uni'?(u>=0?D.uni.nome[u]:''):'',seg:D.dims.seg[D.cli.seg[c]],n:0,aa:0,rev:0,cli:new Set(),ult:''};ag.set(k,a);}
    a.n+=R.n[i];a.aa+=R.aa[i]||0;a.rev=a.rev||R.rev[i];a.cli.add(c);if(R.ult[i]>a.ult)a.ult=R.ult[i];}
  document.getElementById('kpis-mr').innerHTML=[tile('Máquinas a reativar',fi(n),`em ${fi(cl.size)} clientes`),
    tile('Amostras por ano em jogo',fi(aa),'estimativa: 2 por máquina'),tile('Em clientes revenda',fi(rev),n?fp(rev/n)+' das máquinas':'')].join('');
  const lin=[...ag.values()].sort((a,b)=>b.n-a.n||a.k.localeCompare(b.k,'pt-BR')),vis=lin.slice(0,100);
  const mes=v=>v?v.slice(5,7)+'/'+v.slice(0,4):'';
  const cols=md==='seg'?[['k','Segmento'],['cli','Clientes',1],['n','Máquinas',1],['aa','Amostras/ano',1],['ult','Última coleta']]
    :[['k','Cliente'],...(md==='uni'?[['uni','Unidade']]:[]),['seg','Segmento'],['rev','Revenda'],['n','Máquinas',1],['aa','Amostras/ano',1],['ult','Última coleta']];
  const fmt=(c,a)=>c==='cli'?fi(a.cli.size):c==='n'||c==='aa'?fi(a[c]):c==='rev'?(a.rev?'sim':'não'):c==='ult'?mes(a.ult):esc(a[c]||'');
  document.getElementById('mr-lista').innerHTML=vis.length?'<table><thead><tr>'+cols.map(([,t,x])=>`<th class="${x?'r':''}">${esc(t)}</th>`).join('')+'</tr></thead><tbody>'
    +vis.map(a=>'<tr>'+cols.map(([c,,x])=>`<td class="${x?'r':''}">${fmt(c,a)}</td>`).join('')+'</tr>').join('')+'</tbody></table>':'<div class="empty-msg">Nenhuma máquina a reativar para os filtros selecionados.</div>';
  document.getElementById('mr-nota').textContent=(lin.length>vis.length?`Os ${vis.length} maiores de ${fi(lin.length)}. `:'')+R.regra+' A lista máquina a máquina fica na base de dados do projeto.';
}

// ── ciclo de atualização ──
function renderCharts(){const st=LAST,o=serie(st);
  renderKpis(st,o);renderSerie(st,o);renderDia(st);
  barras('g-seg',porCategoria(st,'seg'),'seg');barras('g-lab',porCategoria(st,'lab'),'lab');
  document.getElementById('g-seg-nota').textContent='Realizado nos últimos 12 meses e previsão para os próximos 12, por segmento. Em "'+G.pct_pot+'": realizado ÷ potencial dos clientes do segmento (linha tracejada = 100%).';
  document.getElementById('g-lab-nota').textContent='Mesmo gráfico por laboratório principal do cliente (o laboratório que mais processou amostras dele em 12 meses).';
  renderChurn(st);renderPerdaProg(st);renderHeat(st);renderPotencial(st);renderClientes(st);renderCen();
  renderKr();renderUni(st);renderMr(st);   // T165
  document.querySelectorAll('.seg[data-seg]').forEach(s=>s.querySelectorAll('button').forEach(b=>b.classList.toggle('active',b.dataset.v===modo[s.dataset.seg])));}
function renderPrint(){
  document.getElementById('pc-date').textContent=new Intl.DateTimeFormat('pt-BR',{dateStyle:'long'}).format(new Date());
  const p=D.filtros.filter(f=>sel[f.key].size).map(f=>f.label+': '+[...sel[f.key]].map(v=>rot(f.key,v)).join(', '));
  document.getElementById('pc-filters').textContent=p.length?p.join(' · '):'Todos';}
function refresh(){LAST=compute();for(const w of Object.values(widgets)){w.renderTrigger();if(w.aberto())w.renderList();}renderCharts();renderPrint();}
async function init(){
  D=await A.gunzipJson('payload');N=D.cli.id.length;M=D.meses.length;
  CU=Array.from({length:N},()=>[]);if(D.uni)D.uni.c.forEach((c,u)=>CU[c].push(u));   // T165
  I_MANTER=D.dims.acao.indexOf(D.manter);I_SEM_AL=D.dims.alerta.indexOf(D.sem_alerta);
  I_ALTA=D.dims.pri.indexOf(D.pri_alta);I_INAT=D.dims.pri.indexOf(D.inativo);PRI_COM=new Set(D.pri_com.map(p=>D.dims.pri.indexOf(p)).filter(i=>i>=0));
  for(const f of D.filtros)sel[f.key]=new Set();for(const k of ['seg'])sel[k]=sel[k]||new Set();
  LAST=compute();buildFilters();
  document.getElementById('btn-limpar').addEventListener('click',()=>{for(const s of Object.values(sel))s.clear();refresh();});
  document.querySelectorAll('.seg[data-seg]').forEach(s=>s.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{modo[s.dataset.seg]=b.dataset.v;renderCharts();})));
  document.getElementById('loading').hidden=true;document.querySelectorAll('main>section').forEach(s=>{s.hidden=false;});
  A.iniciar();refresh();}
init().catch(e=>{console.error(e);document.getElementById('loading').textContent='Erro ao carregar o relatório: '+e.message+' (use um navegador atualizado: Edge, Chrome ou Firefox).';});
})();
"""
