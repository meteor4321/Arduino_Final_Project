import {createSpectrumScene} from './scene.js';
try {
 const config=await (await fetch('/config.json',{cache:'no-store'})).json();
 const viewport=document.querySelector('#viewport');
 const labels=config.labels.map(text=>{const el=document.createElement('span');el.textContent=text;document.querySelector('#labels').append(el);return el;});
 const scene=createSpectrumScene(viewport,{...config,live:true,onFrame:({fps,peak})=>{
   document.querySelector('#fps').textContent=`${fps} FPS`;
   scene.labels().forEach(([x,y],i)=>{labels[i].style.left=`${x}px`;labels[i].style.top=`${y}px`;});
   document.querySelector('#status').textContent=peak==null?'目前無明顯訊號':`最強頻帶 #${peak+1}  ${config.labels[peak]} Hz`;
 }});
 document.querySelector('#source').textContent=config.source;
 window.spectrumScene=scene;
 window.spectrumInput=state=>scene.setInput(state);
 window.spectrumReady=true;
 let paused=false,angled=true;
 document.querySelector('#pause').addEventListener('click',event=>{paused=!paused;scene.setPaused(paused);event.target.textContent=paused?'繼續畫面':'暫停畫面';});
 document.querySelector('#angle').addEventListener('click',event=>{angled=!angled;scene.setCamera(angled);event.target.textContent=angled?'正面視角':'斜側視角';});
 document.querySelector('#grid').addEventListener('change',event=>scene.setGrid(event.target.checked));
 console.info('SPECTRUM_READY: MeshPhysicalMaterial / shared scene.js');
} catch(error) {
 document.querySelector('#error').hidden=false;document.querySelector('#error').textContent=`玻璃場景啟動失敗：${error.message}`;
 console.error(error);
}
