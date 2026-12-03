import {createSpectrumScene,sceneDefaults} from './scene.js';

const presets={
  optical:{name:'發光光學玻璃',...sceneDefaults},
  smoke:{name:'煙燻玻璃',roughness:.08,ior:1.5,depth:1,absorption:.85,dispersion:0,exposure:1.1},
  frost:{name:'磨砂玻璃',roughness:.34,ior:1.45,depth:.85,absorption:2.4,dispersion:0,exposure:1.2},
  crystal:{name:'水晶玻璃',roughness:.025,ior:1.85,depth:1.15,absorption:3.3,dispersion:.18,exposure:1.1},
};
const controlsSpec=[
 ['roughness','粗糙度',0,.6,.005,'越低反光越清晰，越高越接近磨砂。'],
 ['ior','折射率',1,2.2,.01,'1 不偏折光線；1.5 可看見背景與殘影的折射。'],
 ['depth','玻璃厚度',.2,1.8,.05,'同時改變實際柱深與光學厚度。'],
 ['absorption','透色距離',.3,5,.05,'越小，穿過玻璃的顏色越深。'],
 ['dispersion','色散',0,.5,.005,'增加折射邊緣的細微彩色分光。'],
 ['exposure','曝光',.4,2,.05,'調整整個場景的明暗。'],
 ['emission','玻璃發光',0,8,.05,'玻璃自身發光強度；0 關閉，越高越亮。'],
 ['bodyEmission','正面發光占比',0,.5,.005,'越高柱身越明亮，過高會遮住透射。'],
 ['bevel','倒角寬度',.01,.2,.005,'占柱寬的比例，越小亮邊越細。'],
 ['bloomStrength','光暈強度',0,3,.05,'亮部向周圍散開的光量；0 關閉光暈。'],
 ['bloomRadius','光暈擴散',0,1,.01,'越大越柔和、擴散範圍越廣。'],
 ['bloomThreshold','光暈門檻',0,2,.01,'越低，越多較暗的區域也會產生光暈。'],
 ['environment','環境反射',0,1.5,.01,'中性攝影棚的反光；越高表面反射越清楚。'],
 ['trailGain','殘影亮度',0,2.5,.05,'只改拖尾明暗，不改停留時間。'],
 ['floorReflection','地面殘像不透明度',0,1,.01,'只畫一層主柱殘像，越低越透明，0 關閉。'],
 ['floorRoughness','地面殘像邊界柔化',0,1,.01,'越高兩側與末端越模糊，不影響主柱。'],
 ['floorLength','倒影長度',.1,3,.05,'倒影平貼地面朝前伸縮；1 與主柱等長，越大越長。'],
 ['floorFade','倒影亮度衰減',.5,15,.25,'越高遠端越亮，不改倒影實際長度。'],
];
const viewport=document.querySelector('#viewport'),status=document.querySelector('#status');
let settings={...sceneDefaults},selected='optical',paused=false,angled=true,scene;
try {
 scene=createSpectrumScene(viewport,{settings,onFrame:({fps})=>{
   status.textContent=`${paused?'靜態比較':'模擬訊號'} · ${fps} FPS`;
 }});
 window.spectrumScene=scene;
 for(const [key,label,min,max,step,help] of controlsSpec){
   const el=document.createElement('label');el.className='control';
   el.innerHTML=`<span class="control-head"><span>${label}</span><output id="${key}-value" for="${key}"></output></span><input id="${key}" type="range" min="${min}" max="${max}" step="${step}"><small>${help}</small>`;
   el.querySelector('input').addEventListener('input',event=>{settings[key]=Number(event.target.value);apply();});
   document.querySelector('#sliders').append(el);
 }
 function apply(){
   scene.applySettings(settings);
   for(const [key] of controlsSpec){document.querySelector(`#${key}`).value=settings[key];document.querySelector(`#${key}-value`).value=settings[key].toFixed(2);}
 }
 function preset(key){
   selected=key;settings={...settings,...presets[key]};
   document.querySelector('#material-name').textContent=presets[key].name;
   for(const button of document.querySelectorAll('[data-preset]'))button.setAttribute('aria-pressed',String(button.dataset.preset===key));
   apply();
 }
 document.querySelectorAll('[data-preset]').forEach(button=>button.addEventListener('click',()=>preset(button.dataset.preset)));
 document.querySelector('#reset').addEventListener('click',()=>{settings={...sceneDefaults};preset(selected);});
 document.querySelector('#pause').addEventListener('click',event=>{paused=!paused;scene.setPaused(paused);event.target.textContent=paused?'繼續動畫':'暫停動畫';});
 document.querySelector('#grid').addEventListener('change',event=>scene.setGrid(event.target.checked));
 const angle=document.querySelector('#angle');angle.textContent='正面視角';
 angle.addEventListener('click',()=>{angled=!angled;scene.setCamera(angled);angle.textContent=angled?'正面視角':'斜側視角';});
 apply();
} catch(error) {
 document.querySelector('#error').hidden=false;document.querySelector('#error').textContent=`無法建立玻璃預覽：${error.message}`;
 status.textContent='預覽啟動失敗';console.error(error);
}
