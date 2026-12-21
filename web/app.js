
import {createElement,Bookmark,BookmarkCheck,Search,SlidersHorizontal,ArrowUpRight,ArrowRight,ChevronLeft,Headphones,Pause,Sunrise,BookOpen,Download,Check,ChartNoAxesColumn,Menu,X} from 'lucide'
const $=s=>document.querySelector(s)
const main=$('main')
const icon=(i,n=20)=>createElement(i,{width:n,height:n,'stroke-width':1.8,'aria-hidden':true}).outerHTML
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const txt=t=>esc(t).replaceAll('—',', ').replaceAll('–','-')
const cap=t=>t? t[0].toUpperCase()+t.slice(1).replaceAll('_',' '):''
const topic=t=>({science_tech:'Science & tech',crime_justice:'Justice'}[t]||cap(t))
const pct=v=>v==null?'N/A':Math.round(v*100)+'%'
const date=(d,long=false)=>new Date(d).toLocaleDateString('en-US',long?{weekday:'long',month:'long',day:'numeric',year:'numeric'}:{month:'short',day:'numeric'})
const stamp=d=>date(d)+' · '+new Date(d).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'})
const get=async path=>{const r=await fetch('/'+path);if(!r.ok)throw Error('Could not load this page.');return r.json()}
const read=(k,f)=>{try{return JSON.parse(localStorage.getItem(k))??f}catch{return f}}
const save=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch{alert('Storage unavailable. Changes will last for this visit only.')}}
let saved=read('saved',[]),historyLog=read('history',[]),calm=read('calm',true),stats,sources,token=0,back='#edition'
const modes={balanced:'Balanced',uplifting:'Uplifting',everything:'Everything',solutions:'Solutions',compare:'Multiple sources',gaps:'Coverage gaps'}
const sides=['left','center','right','unknown'],sideName=s=>s==='unknown'?'Unrated':cap(s)
const headline=s=>txt(calm&&s.calm_title?s.calm_title:s.original)
const plus=(s)=>`<button class="mark" data-save="${s.id}" aria-pressed="${saved.includes(s.id)}" aria-label="${saved.includes(s.id)?'Remove saved story':'Save story'}">${icon(saved.includes(s.id)?BookmarkCheck:Bookmark,21)}</button>`
const counts=s=>[s.left_n,s.center_n,s.right_n,s.n_sources-s.left_n-s.center_n-s.right_n]
const bar=ns=>`<div class="bar" role="img" aria-label="${ns.map((n,i)=>sideName(sides[i])+' '+n).join(', ')}">${ns.map((n,i)=>n?`<span class="b${i}" style="flex:${n}"></span>`:'').join('')}</div>`
const byline=s=>`<div class="byline">${esc(s.publisher)} <span>·</span> ${stamp(s.last_seen)}</div>`
function row(s){
 return `<article class="row"><div><div class="meta"><span>${topic(s.topic)}</span> <span class="tone">${cap(s.tone)}</span>${s.calm_title&&calm?'<span>Reworded</span>':''}</div>
 <h2><a href="#story/${s.id}">${headline(s)}</a></h2>
 ${s.summary?`<p class="excerpt">${txt(s.summary)}</p>`:''}
 ${byline(s)}</div><div class="rowtools">${plus(s)}${s.n_sources>1?`<a class="coverage" href="#story/${s.id}">${bar(counts(s))}${s.n_sources} sources ${icon(ArrowRight,16)}</a>`:''}</div></article>`
}
const empty=(t='No stories match these filters.')=>`<section class="empty"><h2>${t}</h2><a class="cta" href="#edition">Back to the edition</a></section>`
function route(){const [page,query]=location.hash.slice(1).split('?');return [page||'edition',new URLSearchParams(query)]}
const href=(page,p,changes)=>{let x=new URLSearchParams(p);x.delete('offset');for(const [k,v] of Object.entries(changes))v?x.set(k,v):x.delete(k);return '#'+page+(x.size?'?'+esc(x.toString()):'')}
const opt=(obj,selected)=>Object.entries(obj).map(([k,v])=>`<option value="${esc(k)}" ${selected===k?'selected':''}>${esc(v)}</option>`).join('')
const listenButton=()=>`<button class="listen" data-listen>${icon(Headphones,18)} Listen</button>`
function brief(items){
 return `<aside><h2>${icon(Sunrise,28)} Bright spots</h2><p>Good news from this week</p><ol>${items.map(s=>`<li><a href="#story/${s.id}">${headline(s)}</a><div class="byline">${esc(s.publisher)}</div></li>`).join('')}</ol>${items.length?`<a class="action" href="#digest">Open the brief ${icon(ArrowRight,17)}</a>`:'No recent stories.'}</aside>`
}
async function edition(page,p){
 const compare=page==='coverage',mode=p.get('mode')||(compare?'compare':'balanced'),offset=Number(p.get('offset')||0)
 const params=new URLSearchParams(p)
 params.delete('filters');params.set('mode',mode);params.set('limit',13)
 const [items,bright]=await Promise.all([get('feed?'+params),get('digest')])
 const topics=['','world','politics','business','science_tech','health','environment','culture','sports']
 const active=p.get('topic')||''
 if(!topics.includes(active)&&stats.topics.includes(active))topics.push(active)
 const open=['filters','q','tone','lean','source','sort','days'].some(k=>p.has(k))
 const options=compare?['compare','gaps']:['uplifting','balanced','everything','solutions']
 let day=stats.runs[0]?.finished_at
 return `<section class="mast"><h1>${compare?'Coverage':day&&date(day,true)===date(new Date(),true)?'Today’s edition':'Latest edition'}</h1><div class="date">${day?date(day,true):'Waiting for a feed update'}</div>
 <div class="modes">${options.map(m=>`<a ${mode===m?'aria-current="true"':''} href="${href(page,p,{mode:m})}">${modes[m]}</a>`).join('')}</div></section>
 <div class="topics"><div class="topiclist">${topics.map(t=>`<a href="${href(page,p,{topic:t})}" ${t===active?'aria-current="true"':''}>${topic(t)||'All topics'}</a>`).join('')}</div>
 <button data-filter aria-expanded="${open}" aria-controls="filters">${icon(SlidersHorizontal,17)} Filters</button></div>
 <form id="filters" ${open?'':'hidden'}>
 <label>Search<input name="q" type="search" maxlength="150" placeholder="Search stories" value="${esc(p.get('q'))}"></label>
 <label>Topic<select name="topic">${opt({'':'All topics',...Object.fromEntries(stats.topics.map(t=>[t,topic(t)]))},active)}</select></label>
 <label>Source<select name="source">${opt({'':'All sources',...Object.fromEntries(sources.map(s=>[s.id,s.name]))},p.get('source'))}</select></label>
 <label>Tone<select name="tone">${opt({'':'Any tone',neutral:'Neutral',uplifting:'Uplifting',distressing:'Distressing'},p.get('tone'))}</select></label>
 <label>Includes<select name="lean">${opt({'':'Any perspective',left:'Left',center:'Center',right:'Right'},p.get('lean'))}</select></label>
 <label>Period<select name="days">${opt({'1':'24 hours','7':'7 days','30':'30 days','3650':'Archive'},p.get('days')||'7')}</select></label>
 <label>Order<select name="sort">${opt({edition:'Edition',latest:'Latest',coverage:'Most sources'},p.get('sort'))}</select></label>
 <label class="check"><input type="checkbox" name="calm" ${calm?'checked':''}>Calmer headlines</label>
 <button class="cta">Apply</button><a href="#${page}">Reset</a></form>
 ${compare?'<p class="note">Estimated perspectives use the sampled outlets. A gap means one side is absent from this sample. Other publishers may have covered the event.</p>':''}
 <div class="columns"><section>${items.slice(0,12).map(row).join('')||empty()}<div class="pager">${offset?`<a href="${href(page,p,{offset:offset-12})}">Previous page</a>`:''}${items.length>12?`<a href="${href(page,p,{offset:offset+12})}">Next 12 stories ${icon(ArrowRight,16)}</a>`:''}</div></section>${brief(bright)}</div>`
}
$('#utility').innerHTML=`<button data-search aria-label="Search">${icon(Search,22)}</button><a href="#saved" aria-label="Saved stories">${icon(Bookmark,22)}</a><button data-menu aria-label="Menu" aria-expanded="false">${icon(Menu,24)}</button>`


async function render(){
 let id=++token,[page,p]=route()
 if(page==='main'){main.focus();return}
 speechSynthesis?.cancel()
 $('nav').classList.remove('open');$('[data-menu]').setAttribute('aria-expanded','false')
 for(const a of document.querySelectorAll('nav a')){a.removeAttribute('aria-current');if(a.hash==='#'+page)a.setAttribute('aria-current','page')}
 try{
 if(!stats)[stats,sources]=await Promise.all([get('stats'),get('sources')])
 let view
 if(page==='edition'||page==='coverage'){back=location.hash||'#edition';view=await edition(page,p)}
 else view=await secondary(page,p)
 if(id!==token)return
 main.innerHTML=view
 document.title=($('h1')?.textContent||'Reader')+' | PosiNews'
 window.scrollTo(0,0)
 main.focus({preventScroll:true})
 if(p.has('filters'))$('#filters input')?.focus()
 }catch(err){if(id===token){main.innerHTML=empty('Page unavailable. Please try again.');console.error(err)}}
}
window.addEventListener('hashchange',render)
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b)return
 if(b.hasAttribute('data-menu')){b.setAttribute('aria-expanded',$('nav').classList.toggle('open'));return}
 if(b.hasAttribute('data-search')){if($('#filters')){ $('#filters').hidden=false;$('[data-filter]').setAttribute('aria-expanded','true');$('#filters input').focus()}else location.hash='edition?filters=1';return}
 if(b.hasAttribute('data-filter')){const f=$('#filters');f.hidden=!f.hidden;b.setAttribute('aria-expanded',!f.hidden);if(!f.hidden)f.querySelector('input').focus();return}
 if(b.dataset.save){let k=b.dataset.save;saved=saved.includes(k)?saved.filter(t=>t!==k):[k,...saved].slice(0,100);save('saved',saved);if(route()[0]==='saved')render();else b.outerHTML=plus({id:k});return}
 actions(b)
})
document.addEventListener('submit',e=>{
 e.preventDefault()
 const f=e.target,data=new FormData(f)
 if(f.id==='filters'){
 const [page,p]=route()
 calm=data.has('calm'); save('calm',calm);data.delete('calm')
 const link=href(page,p,{...Object.fromEntries(data),filters:null}).replaceAll('&amp;','&')
 if(location.hash===link)render();else location.hash=link
 }else submitForm(f,data)
})
render()

