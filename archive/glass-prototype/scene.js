import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

// 桌面與網頁共用的唯一材質／場景實作；參數命名也共用。
export const sceneDefaults = {
  roughness: .12, ior: 1.5, depth: 1, absorption: 1.2, dispersion: .2,
  exposure: 1.1, emission: .8, environment: .8, bodyEmission: .12, bevel: .035,
  bloomStrength: .2, bloomRadius: .4, bloomThreshold: .55,
  yaw: 20, pitch: 12, floorReflection: .22, floorFade: 3, floorRoughness: .65, floorLength: 1.5,
  trailOpacity: .65, trailPower: .7, trailGain: 1.4, renderScale: 1,
  maxHeightRatio: .95, backdropLight: .6,
};
export function spectrumPalette() {
  // 與 Python BAR_COLORS 相同的 HSV 配色，先定義 sRGB，再由 Three.js 統一轉線性。
  return Array.from({length:16}, (_,i) => {
    const h=i/15*.78*6, c=.95*.8, x=c*(1-Math.abs(h%2-1)), m=.95-c;
    const rgb=h<1?[c,x,0]:h<2?[x,c,0]:h<3?[0,c,x]:h<4?[0,x,c]:h<5?[x,0,c]:[c,0,x];
    return rgb.map(v=>Math.round((v+m)*255));
  });
}
const colorFromRGB = rgb => new THREE.Color().setRGB(...rgb.map(v=>v/255),THREE.SRGBColorSpace);

export function createSpectrumScene(viewport, options={}) {
  let settings={...sceneDefaults,...options.settings};
  const backgroundRGB=options.background || [3,6,9];
  const palette=options.colors || spectrumPalette();
  const renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
  renderer.outputColorSpace=THREE.SRGBColorSpace;
  renderer.toneMapping=THREE.ACESFilmicToneMapping;
  viewport.appendChild(renderer.domElement);
  const scene=new THREE.Scene(); scene.background=colorFromRGB(backgroundRGB);
  const camera=new THREE.PerspectiveCamera(35,1,.1,150);
  const renderTarget=new THREE.WebGLRenderTarget(1,1,{type:THREE.HalfFloatType,samples:4});
  const composer=new EffectComposer(renderer,renderTarget);
  composer.addPass(new RenderPass(scene,camera));
  const bloom=new UnrealBloomPass(new THREE.Vector2(1,1),0,0,0);
  composer.addPass(bloom);composer.addPass(new OutputPass());
  const orbit=new OrbitControls(camera,renderer.domElement);
  orbit.enableDamping=true; orbit.minDistance=10; orbit.maxDistance=65;
  orbit.maxPolarAngle=Math.PI*.49;

  const room=new RoomEnvironment();
  const pmrem=new THREE.PMREMGenerator(renderer);
  const environment=pmrem.fromScene(room,.04);
  scene.environment=environment.texture;
  room.dispose();pmrem.dispose();
  // 中性白光，保留頻帶配色，不再給整個玻璃加青藍底色。
  const key=new THREE.DirectionalLight(0xffffff,.7);key.position.set(-4,9,6);scene.add(key);
  const fill=new THREE.DirectionalLight(0xffffff,.2);fill.position.set(7,3,-2);scene.add(fill);

  const wallCanvas=document.createElement('canvas');wallCanvas.width=2048;wallCanvas.height=1024;
  const wallContext=wallCanvas.getContext('2d');
  const wallTexture=new THREE.CanvasTexture(wallCanvas);wallTexture.colorSpace=THREE.SRGBColorSpace;
  let grid=false;
  function drawWall() {
    const g=wallContext.createRadialGradient(1040,450,20,1040,450,1200);
    g.addColorStop(0,'#141414');g.addColorStop(.55,'#090909');g.addColorStop(1,'#030609');
    wallContext.fillStyle=g;wallContext.fillRect(0,0,2048,1024);
    if(grid) {
      wallContext.lineWidth=2;wallContext.strokeStyle=`rgba(170,170,170,${settings.backdropLight*.6})`;
      wallContext.beginPath();
      for(let x=0;x<=2048;x+=80){wallContext.moveTo(x,0);wallContext.lineTo(x,1024);}
      for(let y=0;y<=1024;y+=80){wallContext.moveTo(0,y);wallContext.lineTo(2048,y);}
      wallContext.stroke();
    }
    wallTexture.needsUpdate=true;
  }
  const wall=new THREE.Mesh(new THREE.PlaneGeometry(36,18),new THREE.MeshBasicMaterial({map:wallTexture}));
  wall.position.set(0,5,-2.1);scene.add(wall);

  // 地面只畫一層主柱色殘像，不再把玻璃的前後反光及垂直拖尾重複投影。
  // 主柱沿 +Y 生長；單層殘像沿地面 +Z 朝前伸縮，方向維持垂直 90 度。
  const floorMaterial=new THREE.ShaderMaterial({
    transparent:true,depthWrite:false,
    uniforms:{heights:{value:new Float32Array(16)},highlights:{value:new Float32Array(16)},
      colors:{value:palette.map(colorFromRGB)},
      reflectionStrength:{value:settings.floorReflection},fadeDistance:{value:settings.floorFade},
      roughness:{value:settings.floorRoughness},startZ:{value:settings.depth*.5},
      lengthScale:{value:settings.floorLength}},
    vertexShader:`
      varying vec3 floorWorld;
      void main(){
        floorWorld=(modelMatrix*vec4(position,1.0)).xyz;
        gl_Position=projectionMatrix*viewMatrix*vec4(floorWorld,1.0);
      }`,
    fragmentShader:`
      uniform float heights[16],highlights[16];uniform vec3 colors[16];
      uniform float reflectionStrength,fadeDistance,roughness,startZ,lengthScale;
      varying vec3 floorWorld;
      void main(){
        int band=int(floor(floorWorld.x/.84+8.0));
        if(band<0 || band>=16)discard;
        float extent=heights[band]*max(lengthScale,.01);
        if(extent<.003)discard;
        float forwardDistance=floorWorld.z-startZ;
        vec2 halfSize=vec2(.335,extent*.5);
        vec2 local=vec2(floorWorld.x-(float(band)-7.5)*.84,forwardDistance-halfSize.y);
        float radius=min(.055,extent*.2);
        vec2 q=abs(local)-halfSize+radius;
        float distance=length(max(q,0.0))+min(max(q.x,q.y),0.0)-radius;
        // 有號距離柔化整個外框：左右、接地端與末端都漸淡，不疊加模糊副本。
        float softness=.008+.075*clamp(roughness,0.0,1.0);
        float edge=1.0-smoothstep(-softness,softness,distance);
        float progress=clamp(forwardDistance/extent,0.0,1.0);
        float fade=exp(-max(forwardDistance,0.0)/max(fadeDistance,.01))*pow(1.0-progress,.8);
        float alpha=clamp(reflectionStrength,0.0,1.0)*edge*fade;
        if(alpha<.0001)discard;
        vec3 tint=mix(colors[band],vec3(1.0),highlights[band]*.75);
        gl_FragColor=vec4(tint,alpha);
      }`,
  });
  const floorGeometry=new THREE.PlaneGeometry(70,60);
  const floorBase=new THREE.Mesh(floorGeometry,new THREE.MeshBasicMaterial({color:colorFromRGB(backgroundRGB)}));
  floorBase.rotation.x=-Math.PI/2;floorBase.position.y=-.03;scene.add(floorBase);
  const floor=new THREE.Mesh(floorGeometry,floorMaterial);
  floor.rotation.x=-Math.PI/2;floor.position.y=-.025;scene.add(floor);

  function drawScene(){composer.render();}

  const bars=[];
  const emissionUniform={value:settings.bodyEmission};
  const white=new THREE.Color(0xffffff);
  for(let i=0;i<16;i++) {
    const tint=colorFromRGB(palette[i]);
    const material=new THREE.MeshPhysicalMaterial({
      color:0xffffff,metalness:0,transmission:1,opacity:1,attenuationColor:tint,
      attenuationDistance:settings.absorption,roughness:settings.roughness,ior:settings.ior,
      thickness:settings.depth,dispersion:settings.dispersion,envMapIntensity:1,
    });
    material.onBeforeCompile=shader=>{
      shader.uniforms.bodyEmission=emissionUniform;
      shader.fragmentShader='uniform float bodyEmission;\n'+shader.fragmentShader;
      shader.fragmentShader=shader.fragmentShader.replace('#include <emissivemap_fragment>',`
        #include <emissivemap_fragment>
        float glassFacing=clamp(abs(dot(normalize(vNormal),normalize(vViewPosition))),0.0,1.0);
        float glassEdge=1.0-glassFacing;
        totalEmissiveRadiance*=bodyEmission+1.6*glassEdge*glassEdge;
      `);
    };
    material.customProgramCacheKey=()=> 'shared-luminous-glass-v2';
    const geometry=new RoundedBoxGeometry(.67,1,1,5,.67*settings.bevel);
    const mesh=new THREE.Mesh(geometry,material);mesh.position.x=(i-7.5)*.84;mesh.frustumCulled=false;
    scene.add(mesh);
    // 以不透明背景光幕供物理玻璃的 transmission pass 取樣；透明排序不會吃掉殘影。
    const trailMaterial=new THREE.ShaderMaterial({
      uniforms:{rgb:{value:new THREE.Vector3(...palette[i].map(v=>v/255))},
        bg:{value:new THREE.Vector3(...backgroundRGB.map(v=>v/255))},
        opacity:{value:settings.trailOpacity},power:{value:settings.trailPower},
        gain:{value:settings.trailGain},exposure:{value:settings.exposure},cutHeight:{value:0}},
      vertexShader:`varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}`,
      fragmentShader:`
        uniform vec3 rgb,bg;uniform float opacity,power,gain,exposure,cutHeight;varying vec2 vUv;
        vec3 linearColor(vec3 c){return mix(c/12.92,pow((c+.055)/1.055,vec3(2.4)),step(vec3(.04045),c));}
        void main(){
          // 主柱下方不鋪彩色底板，讓透射真正看見背景，而非被殘影填成實心。
          if(vUv.y<cutHeight)discard;
          float a=min(.95,opacity*gain*pow(clamp(1.0-vUv.y,0.0,1.0),power));
          a*=smoothstep(0.0,.025,min(vUv.x,1.0-vUv.x));
          vec3 y=linearColor(mix(bg,rgb,a));
          vec3 aa=2.51-2.43*y,bb=.03-.59*y;
          vec3 x=(-bb+sqrt(bb*bb+.56*aa*y))/(2.0*aa);
          gl_FragColor=vec4(x/max(exposure,.01),1.0);
        }`,
      side:THREE.DoubleSide,
    });
    const trail=new THREE.Mesh(new THREE.PlaneGeometry(.67,1),trailMaterial);
    trail.position.x=mesh.position.x;trail.frustumCulled=false;scene.add(trail);
    bars.push({mesh,material,tint,original:geometry.attributes.position.array.slice(),height:0,highlight:0,trail});
  }
  let input=null, paused=false, elapsed=0, previous=performance.now(), frames=0, report=previous;
  let fps=0, strongest=null, disposed=false;
  function updateGeometry(bar,height,highlight,trailHeight) {
    bar.height=height;bar.highlight=highlight;
    const band=bars.indexOf(bar);
    floorMaterial.uniforms.heights.value[band]=height;
    floorMaterial.uniforms.highlights.value[band]=highlight;
    const position=bar.mesh.geometry.attributes.position;
    for(let n=1;n<position.array.length;n+=3)
      position.array[n]=bar.original[n]+Math.sign(bar.original[n])*(Math.max(.002,height)-1)/2;
    position.needsUpdate=true;
    bar.mesh.geometry.computeVertexNormals();
    bar.mesh.position.y=height/2;bar.mesh.visible=height>.003;
    bar.trail.scale.y=Math.max(.001,trailHeight);bar.trail.position.y=trailHeight/2;
    bar.trail.visible=trailHeight>.003;bar.trail.position.z=-settings.depth/2-.035;
    bar.trail.material.uniforms.cutHeight.value=Math.max(0,(height-.025)/Math.max(trailHeight,.001));
    bar.material.attenuationColor.copy(bar.tint).lerp(white,highlight*.8);
    bar.material.emissive.copy(bar.tint).lerp(white,highlight*.75);
    bar.material.emissiveIntensity=settings.emission*(1+highlight*.3);
  }
  function applySettings(next) {
    const oldBevel=settings.bevel;settings={...settings,...next};
    renderer.toneMappingExposure=settings.exposure;
    scene.environmentIntensity=settings.environment;
    bloom.strength=settings.bloomStrength;bloom.radius=settings.bloomRadius;bloom.threshold=settings.bloomThreshold;
    emissionUniform.value=settings.bodyEmission;
    for(const bar of bars) {
      if(oldBevel!==settings.bevel) {
        bar.mesh.geometry.dispose();bar.mesh.geometry=new RoundedBoxGeometry(.67,1,1,5,.67*settings.bevel);
        bar.original=bar.mesh.geometry.attributes.position.array.slice();
      }
      const m=bar.material;
      m.roughness=settings.roughness;m.ior=settings.ior;m.thickness=settings.depth;
      m.attenuationDistance=settings.absorption;m.dispersion=settings.dispersion;m.needsUpdate=true;
      bar.mesh.scale.z=settings.depth;
      const u=bar.trail.material.uniforms;
      u.opacity.value=settings.trailOpacity;u.power.value=settings.trailPower;
      u.gain.value=settings.trailGain;u.exposure.value=settings.exposure;
    }
    floor.visible=settings.floorReflection>0;
    floor.material.uniforms.reflectionStrength.value=settings.floorReflection;
    floor.material.uniforms.fadeDistance.value=settings.floorFade;
    floor.material.uniforms.roughness.value=settings.floorRoughness;
    floor.material.uniforms.startZ.value=settings.depth*.5;
    floor.material.uniforms.lengthScale.value=Math.max(.01,settings.floorLength);
    drawWall();resize();
  }
  function setCamera(angled=true) {
    const yaw=THREE.MathUtils.degToRad(angled?settings.yaw:0);
    const pitch=THREE.MathUtils.degToRad(angled?settings.pitch:7);
    orbit.target.set(0,1.8,0);
    const direction=new THREE.Vector3(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch));
    const aspect=Math.max(viewport.clientWidth,1)/Math.max(viewport.clientHeight,1);
    const distance=Math.max(23,15/aspect);
    camera.position.copy(orbit.target).addScaledVector(direction,distance);orbit.update();
  }
  function resize() {
    const w=Math.max(1,viewport.clientWidth),h=Math.max(1,viewport.clientHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio*settings.renderScale,3));
    renderer.setSize(w,h);composer.setPixelRatio(renderer.getPixelRatio());composer.setSize(w,h);
    camera.aspect=w/h;
    camera.fov=THREE.MathUtils.radToDeg(2*Math.atan(Math.max(7.5/camera.aspect,4.8)/23));
    camera.updateProjectionMatrix();

  }
  const observer=new ResizeObserver(resize);observer.observe(viewport);
  function render(now) {
    if(disposed)return;
    const dt=Math.min((now-previous)/1000,.1);previous=now;
    if(!paused) {
      if(input) {
        strongest=input.peak;
        bars.forEach((bar,i)=>updateGeometry(bar,input.bars[i]*5.4*settings.maxHeightRatio,
          input.highlights[i],input.trails[i]*5.4*settings.maxHeightRatio));
      } else if(!options.live) {
        elapsed+=dt;
        const targets=bars.map((_,i)=>.08+.88*Math.pow((Math.sin(elapsed*1.7+i*.67)+Math.sin(elapsed*.83-i*.41)+2)/4,1.2));
        strongest=targets.indexOf(Math.max(...targets));
        bars.forEach((bar,i)=>{
          const target=targets[i]*5.4*settings.maxHeightRatio;
          const height=bar.height+(target-bar.height)*(1-Math.exp(-dt/.12));
          const highlight=bar.highlight+((i===strongest?1:0)-bar.highlight)*(1-Math.exp(-dt/(i===strongest?.06:.3)));
          updateGeometry(bar,height,highlight,Math.max(target,height+.45));
        });
      }
    }
    orbit.update();drawScene();frames++;
    if(now-report>=1000){fps=Math.round(frames*1000/(now-report));frames=0;report=now;}
    options.onFrame?.({fps,peak:strongest,paused});
  }
  function labels() {
    return bars.map(bar=>{
      const v=new THREE.Vector3(bar.mesh.position.x,-.16,settings.depth*.5).project(camera);
      return [(v.x*.5+.5)*viewport.clientWidth,(-v.y*.5+.5)*viewport.clientHeight];
    });
  }
  applySettings(settings);setCamera(true);
  renderer.setAnimationLoop(render);
  return {
    applySettings,setCamera,resize,labels,
    setGrid(value){grid=value;drawWall();},
    setPaused(value){paused=value;},
    setInput(value){input=value;},
    snapshot(){drawScene();return renderer.domElement.toDataURL('image/png');},
    info(){return {material:bars[0].material.type,bars:bars.length,transmission:bars[0].material.transmission,
      palette,settings:{...settings},fps,peak:strongest,live:!!options.live};},
    dispose(){
      disposed=true;renderer.setAnimationLoop(null);observer.disconnect();orbit.dispose();
      for(const bar of bars){bar.mesh.geometry.dispose();bar.material.dispose();bar.trail.geometry.dispose();bar.trail.material.dispose();}
      wall.geometry.dispose();wall.material.dispose();wallTexture.dispose();floor.geometry.dispose();floor.material.dispose();floorBase.material.dispose();
      environment.dispose();bloom.dispose();composer.dispose();renderer.dispose();renderer.domElement.remove();
    },
  };
}
