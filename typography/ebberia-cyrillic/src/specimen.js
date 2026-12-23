'use strict';
const by=id=>document.getElementById(id);
const alphabet=Array.from('АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ');
const samples={
  book:'За окном шёл тихий дождь. В тёплой комнате пахло яблоками и свежим хлебом. На подоконнике дремал рыжий кот, укрыв лапы хвостом.',
  dialog:'— Ещё чашку чая?\n— Да, с мёдом. И, пожалуйста, чуть-чуть лимона.\n— А пирог?\n— Куда же без него!',
  pan:'Съешь же ещё этих мягких французских булок, да выпей чаю. Широкая южная аллея. Подъём в шесть утра.',
  number:'№ 01 · 23:45 · 0123456789\n«Ёлки и клёны» — 24 листа.\nЛёд, иней… −15 °C. 1 + 2 = 3.\nДом, до́ма, дома́. Үү.',
  pairs:'А В Е К М Н О Р С Т Х\nАВЕКМНОРСТХ\nа е о р с у х',
  latin:'Rain fell softly outside. The warm room smelled of apples and fresh bread. A ginger cat slept on the table.'
};
const twins='A B E K M H O P C T X\nABEKMHOPCTX\na e o p c y x';
let face='Garamond', fontLabel='EB Garamond', foreign=null, position=0, mode='pair', sample='book', own='';
const root=document.documentElement;
const ref=by('compareWith');
let renderId, loadNumber=0;
const probe=document.createElement('canvas').getContext('2d',{willReadFrequently:true});
const missing=new Set();
function detectFallback(family){
  // If changing only the fallback changes the ink, the file did not supply
  // this letter. Never label the fallback as the user's own Cyrillic glyph.
  const canvas=probe.canvas;
  canvas.width=96;
  canvas.height=96;
  function ink(ch,backup){
    probe.clearRect(0,0,96,96);
    probe.font='60px '+family+','+backup;
    probe.fillText(ch,5,69);
    return probe.getImageData(0,0,96,96).data;
  }
  missing.clear();
  for(const upper of [...alphabet,'Ү']){
    for(const ch of [upper,upper.toLowerCase()]){
      const a=ink(ch,'Study'), b=ink(ch,'Garamond');
      if(a.some((v,i)=>v!==b[i]))missing.add(ch);
    }
  }
}
function lacksLetters(text){
  if(face==='Website')return /[А-Яа-яЁёҮү]/.test(text);
  return face==='personal'&&Array.from(text).some(c=>missing.has(c));
}
function measure(){
  const width=Math.floor(by('first').getBoundingClientRect().width);
  by('widths').textContent='Ширина образца '+width+' px';
  for(const [id,caption] of [['first','ma'],['second','mb']]){
    if(by(id).classList.contains('unavailable')){
      by(caption).textContent='';
      continue;
    }
    const el=by(id);
    const clone=el.cloneNode(true);
    clone.removeAttribute('id');
    Object.assign(clone.style,{position:'absolute',visibility:'hidden',left:'0',top:'0',margin:'0',minHeight:'0',height:'auto',fontFamily:getComputedStyle(el).fontFamily,width:el.getBoundingClientRect().width+'px'});
    document.body.append(clone);
    const n=Math.round(clone.getBoundingClientRect().height/parseFloat(getComputedStyle(clone).lineHeight));
    clone.remove();
    const word=n%10===1&&n%100!==11?'строка':([2,3,4].includes(n%10)&&![12,13,14].includes(n%100)?'строки':'строк');
    by(caption).textContent=n+' '+word;
  }
}
function redraw(){
  cancelAnimationFrame(renderId);
  renderId=requestAnimationFrame(measure);
}
function display(){
  const s=by('scale').value;
  const limit=Number(by('limit').value);
  root.style.setProperty('--wrap',limit?limit+'px':'100%');
  for(const btn of document.querySelectorAll('[data-size]')){
    btn.setAttribute('aria-pressed',String(btn.dataset.size===s));
  }
  root.style.setProperty('--scale',s+'px');
  root.style.setProperty('--ratio',(Number(s)-14)*2+'%');
  by('value').value=s+' px';
  by('scale').setAttribute('aria-valuetext',s+' пикселей');
  const body=sample==='own'?own:samples[sample];
  by('first').textContent=body;
  by('second').textContent=sample==='pairs'?twins:body;
  by('example').value=sample;
  by('msg').hidden=true;
  const absent=lacksLetters(by('second').textContent);
  by('second').classList.toggle('unavailable',absent);
  if(absent){
    by('second').textContent='В выбранном шрифте не хватает букв. Выберите «Похожие буквы» или «Латиница».';
  }else if(sample==='pairs'){
    message('Слева стоят русские буквы, справа их латинские аналоги.');
  }else if(face==='personal'){
    message('Локальный файл. Для сравнения с латиницей выберите «Похожие буквы».');
  }
  redraw();
  document.fonts.ready.then(redraw);
}
function message(text){
  by('msg').textContent=text;
  by('msg').hidden=false;
}
function setReference(name){
  face=ref.value=name;
  fontLabel=ref.selectedOptions[0].textContent;
  root.style.setProperty('--ref',name==='personal'?'LocalProof':face);
  if(face==='Website')sample='pairs';
  if(face==='personal'&&sample==='pairs')sample='book';
  display();
}
ref.onchange=()=>setReference(ref.value);
by('scale').oninput=display;
by('limit').onchange=display;
for(const btn of document.querySelectorAll('[data-size]'))btn.onclick=()=>{
  by('scale').value=btn.dataset.size;
  display();
};
by('theme').onclick=()=>{
  const dark=root.classList.toggle('night');
  const label=dark?'Светлая тема':'Тёмная тема';
  by('theme').querySelector('use').setAttribute('href',dark?'#sun':'#moon');
  by('theme').title=label;
  by('theme').setAttribute('aria-label',label);
};
by('reset').onclick=()=>{
  loadNumber++;
  by('limit').value='0';
  by('scale').value=28;
  sample='book';
  setReference('Garamond');
};
by('load').onclick=()=>by('local').click();
by('local').onchange=async e=>{
  const file=e.target.files[0];
  const request=++loadNumber;
  e.target.value='';
  if(!file)return;
  if(!/\.(woff2?|otf|ttf)$/i.test(file.name)||file.size>32*1024*1024){
    message('Подойдёт TTF, OTF, WOFF или WOFF2 размером до 32 МБ.');
    return;
  }
  try{
    const next=await new FontFace('LocalProof',await file.arrayBuffer()).load();
    await Promise.all(['Study','Garamond'].map(f=>document.fonts.load('60px '+f,'Аа')));
    if(request!==loadNumber)return;
    if(foreign)document.fonts.delete(foreign);
    foreign=next;
    document.fonts.add(foreign);
    detectFallback('LocalProof');
    const option=ref.querySelector('[value=personal]');
    option.hidden=false;
    option.textContent=file.name.replace(/\.[^.]+$/,'').slice(0,40)||'Свой шрифт';
    setReference('personal');
  }catch{if(request===loadNumber)message('Не удалось открыть этот шрифт. Попробуйте другой файл.')}
};
function edit(){
  by('input').value=own||by('first').textContent;
  by('input').setCustomValidity('');
  by('edit').showModal();
  by('input').select();
}
by('change').onclick=edit;
by('example').onchange=event=>{
  if(event.target.value==='own'){event.target.value=sample;edit();return;}
  sample=event.target.value;
  display();
};
by('input').oninput=()=>by('input').setCustomValidity('');
by('form').onsubmit=event=>{
  event.preventDefault();
  if(!by('input').value.trim()){
    by('input').setCustomValidity('Введите текст');
    by('input').reportValidity();
    return;
  }
  own=by('input').value.trim();
  sample='own';
  by('edit').close();
  display();
};
function glyph(i){
  const upper=alphabet[i],lower=upper.toLowerCase();
  return mode==='cap'?upper:mode==='low'?lower:upper+lower;
}
function show(index){
  position=(index+alphabet.length)%alphabet.length;
  const pair=glyph(position);
  by('big1').textContent=by('big2').textContent=pair;
  const key=alphabet[position];
  const counterpart={'А':'Aa','В':'B','Е':'Ee','К':'K','М':'M','Н':'H','О':'Oo','Р':'Pp','С':'Cc','Т':'T','У':'y','Х':'Xx'}[key]||'';
  if(!by('zoom').open)by('analogs').checked=sample==='pairs';
  const parallel=by('analogs').checked;
  const analog=Array.from(counterpart).filter(c=>mode==='pair'||(mode==='cap')===(c===c.toUpperCase())).join('');
  if(parallel&&analog){
    by('big2').textContent=analog;
    if(pair.length!==analog.length)by('big1').textContent=analog===analog.toUpperCase()?key:key.toLowerCase();
  }
  by('against').textContent=fontLabel+(parallel?' · лат.':'');
  const absent=parallel?!analog:lacksLetters(pair);
  by('big2').classList.toggle('empty',absent);
  if(absent)by('big2').textContent=parallel?'Нет аналога':'Нет буквы в шрифте';
  by('zt').textContent='Буква '+alphabet[position];
  by('counter').textContent=(position+1)+' / 33';
  if(!by('zoom').open)by('zoom').showModal();
}
function renderGrid(){
  const grid=by('letters');
  grid.replaceChildren();
  alphabet.forEach((upper,i)=>{
    const b=document.createElement('button');
    b.textContent=glyph(i);
    b.setAttribute('aria-label','Увеличить букву '+upper);
    b.onclick=()=>show(i);
    grid.append(b);
  });
}
by('analogs').onchange=()=>show(position);
by('prev').onclick=()=>show(position-1);
by('next').onclick=()=>show(position+1);
by('zoom').onkeydown=event=>{
  if(event.key==='ArrowLeft')show(position-1);
  if(event.key==='ArrowRight')show(position+1);
};
for(const b of document.querySelectorAll('[data-dismiss]'))b.onclick=()=>b.closest('dialog').close();
for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>{
  mode=b.dataset.mode;
  for(const x of document.querySelectorAll('[data-mode]'))x.setAttribute('aria-pressed',String(x===b));
  renderGrid();
};
window.addEventListener('resize',redraw);
document.fonts.addEventListener('loadingdone',redraw);
renderGrid();
display();
