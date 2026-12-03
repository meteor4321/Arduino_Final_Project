"""本機倒角玻璃與 HDR Bloom；沿用既有音訊狀態，不依賴瀏覽器。

以透視相機追蹤有厚度的圓角長方體及平面地面倒影；環境反射與吸收是近似模型，
不是 Three.js 的逐像素移植，也不做透明物件彼此之間的多重折射。
"""

VERTEX_SHADER = """#version 330
out vec2 uv;
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

SCENE_SHADER = """#version 330
in vec2 uv;
out vec4 frag;
uniform vec2 size;
uniform float bars[16];
uniform float trails[16];
uniform float highlights[16];
uniform vec3 colors[16];
uniform vec3 background;
uniform vec3 peak_color;
uniform vec4 style; // max height, trail gain, trail opacity, trail power
uniform vec4 optical; // roughness, IOR, depth, attenuation distance
uniform vec3 lighting; // dispersion, emission, environment
uniform vec3 detail; // bevel fraction, backdrop light, body emission
uniform vec3 ground; // reflection strength, fade distance, roughness
uniform float exposure;
uniform vec3 camera_origin;
uniform vec3 camera_right;
uniform vec3 camera_up;
uniform vec3 camera_forward;
uniform vec2 camera_span;

vec3 linearColor(vec3 c) {
    return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}
// 與合成器的保色調映射互逆；殘影沿用原本在顯示空間定義的透明度。
vec3 displayRadiance(vec3 srgb) {
    vec3 c = linearColor(clamp(srgb, 0.0, 0.99));
    float y = max(max(c.r, c.g), c.b);
    float a = 2.51 - 2.43 * y;
    float b = 0.03 - 0.59 * y;
    float x = (-b + sqrt(b*b + 0.56*a*y)) / (2.0*a);
    return c * x / max(y * exposure, 0.00001);
}
float boxDistance(vec3 p, vec3 h, float radius) {
    vec3 q = abs(p) - h + radius;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - radius;
}
vec3 boxNormal(vec3 p, vec3 h, float radius) {
    vec3 q = abs(p) - h + radius;
    if (max(q.x,max(q.y,q.z)) > 0.0)
        return normalize(max(q, vec3(0.0)) * sign(p));
    if (q.x > max(q.y,q.z)) return vec3(sign(p.x),0,0);
    if (q.y > q.z) return vec3(0,sign(p.y),0);
    return vec3(0,0,sign(p.z));
}
void shape(int band, out vec3 center, out vec3 h, out float radius) {
    float height = bars[band] * style.x * 5.4;
    h = vec3(0.67, max(height,0.0001), optical.z) * 0.5;
    center = vec3((float(band)-7.5)*0.84, h.y, 0.0);
    radius = max(0.0001, min(0.67*detail.x, min(h.y,h.z)*0.9));
}
// 每條光線先與各柱包圍盒相交，再只對候選柱追蹤倒角；側視時可正確遮擋。
int traceBars(vec3 ro, vec3 rd, float limit, out vec3 p, out vec3 n) {
    int found = -1;
    float nearest = limit;
    vec3 inv = 1.0 / mix(rd, vec3(0.000001), lessThan(abs(rd),vec3(0.000001)));
    for (int i=0; i<16; i++) {
        if (bars[i] < 0.001) continue;
        vec3 center,h; float radius;
        shape(i,center,h,radius);
        vec3 local = ro-center;
        vec3 t0=(-h-local)*inv, t1=(h-local)*inv;
        vec3 lo=min(t0,t1), hi=max(t0,t1);
        float entry=max(max(lo.x,lo.y),lo.z);
        float exit=min(min(hi.x,hi.y),hi.z);
        if (exit < max(entry,0.0) || entry > nearest) continue;
        float t=max(entry,0.0);
        for (int j=0; j<40; j++) {
            vec3 q=local+rd*t;
            float d=boxDistance(q,h,radius);
            if (d < 0.0006) {
                if (t < nearest) { nearest=t; found=i; p=ro+rd*t; n=boxNormal(q,h,radius); }
                break;
            }
            t += max(d,0.0003);
            if (t > min(exit,nearest)) break;
        }
    }
    return found;
}
vec3 environment(vec3 d, float roughness) {
    // 中性白色棚燈，避免先前青藍環境造成色偏。反光位置由表面法線決定。
    float spread=0.045+roughness*0.22;
    float key=exp(-pow(abs(d.x+0.28)/(0.035+roughness*0.20),4.0))
        * exp(-pow(abs(d.y+0.10)/0.48,4.0))*smoothstep(0.0,0.3,d.z);
    float strip=exp(-pow(abs(d.x+0.60)/spread,2.0))*smoothstep(-0.5,0.1,d.z);
    float ceiling=pow(max(d.y,0.0),12.0)*(0.5+0.5*max(d.z,0.0));
    float back=exp(-pow(abs(d.x+0.15)/0.32,4.0))*smoothstep(0.0,0.6,-d.z);
    return vec3(0.025+4.5*key+2.5*strip+2.0*ceiling+0.20*back);
}
vec3 backgroundScene(vec3 ro, vec3 rd) {
    vec3 base=linearColor(background);
    float wallT=rd.z < -0.00001 ? (-3.0-ro.z)/rd.z : 10000.0;
    if (wallT < 0.0) wallT=10000.0;
    float floorT=rd.y < -0.00001 ? -ro.y/rd.y : 10000.0;
    if (floorT < 0.0) floorT=10000.0;
    float limit=min(wallT,floorT);
    if (wallT < floorT && wallT < 9999.0) {
        vec3 q=ro+rd*wallT;
        float pool=exp(-dot(q.xy-vec2(0,2.4),q.xy-vec2(0,2.4))*0.025);
        // 弱中性格線是透射參照，沒有覆蓋全畫面的有色光帶。
        vec2 grid=abs(fract(q.xy/vec2(1.2,0.8))-0.5);
        float line=1.0-smoothstep(0.008,0.022,min(grid.x,grid.y));
        float card=exp(-pow(abs(q.x+4.0)/0.14,4.0))*exp(-pow(abs(q.y-2.5)/2.8,4.0));
        base += vec3(detail.y*(0.028*pool+0.045*line+0.24*card));
    } else if (floorT < 9999.0) {
        vec3 q=ro+rd*floorT;
        base += vec3(0.006+0.012*exp(-dot(q.xz,q.xz)*0.025));
    }
    // 殘影是柱後的透明光幕，主視角、玻璃折射與地面反射共用同一份狀態。
    float planeZ=-optical.z*0.5-0.035;
    float t=abs(rd.z)>0.00001 ? (planeZ-ro.z)/rd.z : -1.0;
    if (t > 0.0 && t < limit) {
        vec3 q=ro+rd*t;
        int i=int(floor(q.x/0.84+8.0));
        if (i>=0 && i<16) {
            float x=abs(q.x-(float(i)-7.5)*0.84);
            float height=trails[i]*style.x*5.4;
            if (height>0.001 && q.y>=0.0 && q.y<height && x<0.335) {
                float alpha=min(0.95,style.y*style.z*pow(clamp(1.0-q.y/height,0.0,1.0),style.w));
                alpha*=1.0-smoothstep(0.310,0.335,x);
                // 保留原本殘影的顯示亮度，不再被深色體積吸收或曝光二次壓暗。
                vec3 trail=displayRadiance(mix(background,colors[i],alpha));
                base += max(trail-linearColor(background),vec3(0.0));
            }
        }
    }
    return base;
}
vec3 exitPoint(vec3 entry, vec3 ray, vec3 h, float radius) {
    vec3 p=entry+ray*0.003;
    for (int j=0; j<64; j++) {
        float d=boxDistance(p,h,radius);
        if (d > -0.0005) break;
        p+=ray*max(-d,0.0005);
    }
    return p;
}
vec3 shadeGlass(int i, vec3 p, vec3 n, vec3 rd) {
    vec3 center,h; float radius;
    shape(i,center,h,radius);
    float facing=clamp(dot(-rd,n),0.0,1.0), grazing=1.0-facing;
    float peak=highlights[i];
    vec3 tint=linearColor(mix(colors[i],peak_color,peak*0.8));
    vec3 transmission=vec3(0.0), internal=vec3(0.0);
    for (int ch=0; ch<3; ch++) {
        float ior=max(1.0,optical.y+float(ch-1)*lighting.x*(optical.y-1.0)*0.04);
        vec3 ray=refract(rd,n,1.0/ior);
        vec3 exit=exitPoint(p-center-n*0.0008,ray,h,radius);
        vec3 backN=boxNormal(exit,h,radius);
        float distance=length(exit-(p-center));
        // 不再向白色混合吸收色；原始頻帶色直接決定體積透色。
        float absorption=pow(max(tint[ch],0.005),distance/optical.w);
        vec3 outgoing=refract(ray,-backN,ior);
        float f0=pow((ior-1.0)/(ior+1.0),2.0);
        float backF=f0+(1.0-f0)*pow(1.0-clamp(dot(ray,backN),0.0,1.0),5.0);
        if (dot(outgoing,outgoing)<0.01) backF=1.0;
        vec3 safeRay=dot(outgoing,outgoing)<0.01 ? ray : outgoing;
        vec3 behind=backgroundScene(exit+center+safeRay*0.004,safeRay);
        transmission[ch]=behind[ch]*absorption*(1.0-backF);
        internal[ch]=environment(reflect(ray,backN),optical.x)[ch]*lighting.z
            *absorption*absorption*backF;
    }
    float f0=pow((optical.y-1.0)/(optical.y+1.0),2.0);
    float fresnel=f0+(1.0-f0)*pow(grazing,5.0);
    vec3 reflected=environment(reflect(rd,n),optical.x)*lighting.z;
    vec3 material=(transmission+internal)*(1.0-fresnel)+reflected*fresnel;
    vec3 emission=linearColor(mix(colors[i],peak_color,peak*0.75));
    material += emission*lighting.y*(1.0+peak*0.3)*(detail.z+1.6*grazing*grazing);
    return material;
}
vec3 reflectedScene(vec3 ro, vec3 rd) {
    vec3 p,n;
    int i=traceBars(ro,rd,1000.0,p,n);
    return i<0 ? backgroundScene(ro,rd) : shadeGlass(i,p,n,rd);
}
void main() {
    float chartHeight=max(size.y-106.0,1.0);
    vec2 screen=vec2(uv.x*2.0-1.0,((uv.y*size.y-58.0)/chartHeight)*2.0-1.0);
    if (abs(screen.y)>1.0) { frag=vec4(linearColor(background),1.0); return; }
    vec3 ro=camera_origin;
    vec3 rd=normalize(camera_forward+camera_right*screen.x*camera_span.x+camera_up*screen.y*camera_span.y);
    vec3 color=backgroundScene(ro,rd);
    float floorT=rd.y < -0.00001 ? -ro.y/rd.y : 1000.0;
    vec3 p,n;
    int i=traceBars(ro,rd,max(floorT,0.0),p,n);
    if (i>=0) color=shadeGlass(i,p,n,rd);
    else if (floorT>0.0 && floorT<1000.0 && ground.x>0.0) {
        vec3 hit=ro+rd*floorT;
        vec3 mirror=reflect(rd,vec3(0,1,0));
        vec3 reflection=reflectedScene(hit+vec3(0,0.002,0),mirror);
        if (ground.z>0.001) {
            // 確定性多光線取樣，地面粗糙度只模糊倒影，不模糊主柱及殘影。
            vec3 tangent=normalize(cross(mirror,vec3(0,1,0)));
            vec3 bitangent=normalize(cross(tangent,mirror));
            float spread=ground.z*0.035;
            reflection = reflection*0.4
                +reflectedScene(hit+vec3(0,0.002,0),normalize(mirror+tangent*spread))*0.15
                +reflectedScene(hit+vec3(0,0.002,0),normalize(mirror-tangent*spread))*0.15
                +reflectedScene(hit+vec3(0,0.002,0),normalize(mirror+bitangent*spread))*0.15
                +reflectedScene(hit+vec3(0,0.002,0),normalize(mirror-bitangent*spread))*0.15;
        }
        float fade=exp(-max(hit.z,0.0)/max(ground.y,0.01))*smoothstep(-1.0,-0.65,screen.y);
        float horizon=pow(1.0-abs(rd.y),3.0);
        color=mix(color,reflection,clamp(ground.x*fade*(0.55+0.45*horizon),0.0,1.0));
    }
    frag=vec4(max(color,vec3(0.0)),1.0);
}
"""

BRIGHT_SHADER = """#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D source;
uniform float threshold;
void main() {
    vec3 c = texture(source, uv).rgb;
    float luminance = dot(c, vec3(0.2126, 0.7152, 0.0722));
    float gate = smoothstep(threshold, threshold + 0.08, luminance);
    frag = vec4(c * gate, 1.0);
}
"""

BLUR_SHADER = """#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D source;
uniform vec2 direction;
void main() {
    vec3 c = texture(source, uv).rgb * 0.227027;
    c += texture(source, uv + direction * 1.384615).rgb * 0.316216;
    c += texture(source, uv - direction * 1.384615).rgb * 0.316216;
    c += texture(source, uv + direction * 3.230769).rgb * 0.070270;
    c += texture(source, uv - direction * 3.230769).rgb * 0.070270;
    frag = vec4(c, 1.0);
}
"""

COMPOSITE_SHADER = """#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D scene;
uniform sampler2D bloom0;
uniform sampler2D bloom1;
uniform sampler2D bloom2;
uniform float strength;
uniform float exposure;
vec3 aces(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
void main() {
    vec3 glow = texture(bloom0, uv).rgb * 1.2 + texture(bloom1, uv).rgb * 0.9
        + texture(bloom2, uv).rgb * 0.6;
    // 以最大通道決定壓縮倍率，所有 RGB 同乘；避免逐通道曲線把飽和色推成灰黃。
    vec3 hdr = max((texture(scene, uv).rgb + glow * strength) * exposure, vec3(0.0));
    float peak = max(max(hdr.r, hdr.g), hdr.b);
    vec3 c = hdr * aces(vec3(peak)).x / max(peak, 0.00001);
    c = mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
    frag = vec4(c, 1.0);
}
"""



def camera_frame(size, settings):
    """以完整柱高與倒影的包圍範圍構圖；視窗比例改變時仍保留所有頻帶。"""
    import math
    yaw = math.radians(max(-55, min(55, settings.GLASS_CAMERA_YAW)))
    pitch = math.radians(max(3, min(45, settings.GLASS_CAMERA_PITCH)))
    right = (math.cos(yaw), 0.0, -math.sin(yaw))
    forward = (-math.sin(yaw)*math.cos(pitch), -math.sin(pitch), -math.cos(yaw)*math.cos(pitch))
    up = (-math.sin(yaw)*math.sin(pitch), math.cos(pitch), -math.cos(yaw)*math.sin(pitch))
    aspect = max(size[0], 1) / max(size[1]-106, 1)
    span = (math.tan(math.radians(17.5))*aspect, math.tan(math.radians(17.5)))
    target = (0.0, 1.45, 0.0)
    distance = 1.0
    for x in (-6.8, 6.8):
        for y in (-2.25, 5.4*settings.MAX_HEIGHT_RATIO+0.12):
            for z in (-settings.GLASS_DEPTH/2, settings.GLASS_DEPTH/2):
                offset = (x-target[0], y-target[1], z-target[2])
                depth = sum(a*b for a,b in zip(offset,forward))
                for axis, extent in ((right,span[0]),(up,span[1])):
                    distance = max(distance, abs(sum(a*b for a,b in zip(offset,axis)))*1.06/extent-depth)
    origin = tuple(a-b*distance for a,b in zip(target,forward))
    return dict(camera_origin=origin, camera_right=right, camera_up=up,
                camera_forward=forward, camera_span=span)


def band_label_positions(size, settings):
    """回傳每根柱腳下方的邏輯像素座標，供 pyglet 在 Bloom 之後畫字。"""
    camera = camera_frame(size, settings)
    positions = []
    for i in range(16):
        offset = ((i-7.5)*0.84-camera['camera_origin'][0],
                  -0.15-camera['camera_origin'][1], -camera['camera_origin'][2])
        depth = sum(a*b for a,b in zip(offset,camera['camera_forward']))
        x = sum(a*b for a,b in zip(offset,camera['camera_right'])) / (depth*camera['camera_span'][0])
        y = sum(a*b for a,b in zip(offset,camera['camera_up'])) / (depth*camera['camera_span'][1])
        positions.append(((x+1)*size[0]/2,58+(y+1)*max(size[1]-106,1)/2))
    return positions

class GlassRenderer:
    """所有中間畫面存於半精度 HDR 紋理，調整大小時重建並釋放舊資源。"""

    def __init__(self, ctx, np, settings):
        self.ctx, self.np, self.settings = ctx, np, settings
        self.programs = []
        self.vaos = []
        self.targets = []
        self.textures = []
        self.framebuffer_size = None
        try:
            for shader in (SCENE_SHADER, BRIGHT_SHADER, BLUR_SHADER, COMPOSITE_SHADER):
                program = ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=shader)
                self.programs.append(program)
                self.vaos.append(ctx.vertex_array(program, []))
            self.scene, self.bright, self.blur, self.composite = self.programs
            self.scene['colors'].write((np.asarray(settings.BAR_COLORS, dtype='f4') / 255).tobytes())
            self.scene['background'].value = tuple(c / 255 for c in settings.BACKGROUND_RGB)
            self.scene['peak_color'].value = tuple(c / 255 for c in settings.PEAK_RGB)
            self.scene['style'].value = (settings.MAX_HEIGHT_RATIO, settings.GLASS_TRAIL_GAIN,
                                         settings.TRAIL_OPACITY, settings.TRAIL_FADE_POWER)
            self.scene['optical'].value = (settings.GLASS_ROUGHNESS, settings.GLASS_IOR,
                                           max(0.01, settings.GLASS_DEPTH), max(0.01, settings.GLASS_ATTENUATION_DISTANCE))
            self.scene['lighting'].value = (settings.GLASS_DISPERSION, settings.GLASS_EMISSION, settings.GLASS_ENVIRONMENT)
            self.scene['detail'].value = (max(0.01, min(0.45, settings.GLASS_BEVEL)),
                                          settings.GLASS_BACKDROP_LIGHT, settings.GLASS_BODY_EMISSION)
            self.scene['ground'].value = (settings.GLASS_FLOOR_REFLECTION,
                                           max(0.01, settings.GLASS_FLOOR_FADE), settings.GLASS_FLOOR_ROUGHNESS)
            self.scene['exposure'].value = settings.GLASS_EXPOSURE
            self.bright['source'].value = self.blur['source'].value = 0
            self.bright['threshold'].value = settings.BLOOM_THRESHOLD
            for unit, name in enumerate(('scene', 'bloom0', 'bloom1', 'bloom2')):
                self.composite[name].value = unit
            self.composite['strength'].value = settings.BLOOM_STRENGTH
            self.composite['exposure'].value = settings.GLASS_EXPOSURE
        except Exception:
            self.release()
            raise

    def _release_targets(self):
        for target in self.targets:
            target.release()
        for texture in self.textures:
            texture.release()
        self.targets.clear()
        self.textures.clear()
        self.framebuffer_size = None

    def _resize(self, framebuffer):
        import moderngl

        if framebuffer == self.framebuffer_size:
            return
        self._release_targets()
        # 先提高主場景解析度，再線性縮回視窗；細倒角與斜邊不會呈現鋸齒碎線。
        scale = max(1.0, min(2.0, self.settings.GLASS_RENDER_SCALE))
        limit = self.ctx.info['GL_MAX_TEXTURE_SIZE']
        scale = min(scale, limit / max(framebuffer))
        sizes = [tuple(max(1, round(value * scale)) for value in framebuffer)]
        for divisor in (2, 4, 8):
            level_size = tuple(max(1, value // divisor) for value in framebuffer)
            sizes.extend((level_size, level_size))
        try:
            for dimensions in sizes:
                texture = self.ctx.texture(dimensions, 3, dtype='f2')
                self.textures.append(texture)
                texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
                texture.repeat_x = texture.repeat_y = False
                self.targets.append(self.ctx.framebuffer(color_attachments=[texture]))
            self.framebuffer_size = framebuffer
        except Exception:
            self._release_targets()
            raise

    def _pass(self, target, vao):
        target.use()
        self.ctx.viewport = (0, 0, *target.size)
        vao.render(vertices=3)

    def draw(self, size, framebuffer, state):
        import moderngl

        if min(*size, *framebuffer) <= 0:
            return
        # 先記錄呼叫端的 framebuffer，避免離屏測試或視窗重畫時輸出到錯誤目標。
        destination = self.ctx.fbo
        self._resize(tuple(framebuffer))
        self.ctx.disable(moderngl.BLEND | moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        s, np = self.settings, self.np
        self.scene['size'].value = size
        camera = camera_frame(size, s)
        for key, value in camera.items():
            self.scene[key].value = value
        fractions = np.clip((state.levels - s.MIN_DB) / (s.MAX_DB - s.MIN_DB), 0, 1)
        for name, values in (('bars', fractions), ('trails', state.trails), ('highlights', state.highlights)):
            self.scene[name].write(np.asarray(values, dtype='f4').tobytes())
        self._pass(self.targets[0], self.vaos[0])
        self.textures[0].use(0)
        self._pass(self.targets[1], self.vaos[1])
        spread = 1.0 + max(0.0, min(1.0, s.BLOOM_RADIUS)) * 3.0
        for first in (1, 3, 5):
            if first > 1:
                # 在較低解析度直接取樣前一層模糊結果，形成多尺度光暈。
                self.textures[first - 2].use(0)
            else:
                self.textures[first].use(0)
            width, height = self.targets[first].size
            self.blur['direction'].value = (spread / width, 0)
            self._pass(self.targets[first + 1], self.vaos[2])
            self.textures[first + 1].use(0)
            self.blur['direction'].value = (0, spread / height)
            self._pass(self.targets[first], self.vaos[2])
        for unit, index in enumerate((0, 1, 3, 5)):
            self.textures[index].use(unit)
        destination.use()
        self.ctx.viewport = (0, 0, *framebuffer)
        self.vaos[3].render(vertices=3)

    def release(self):
        self._release_targets()
        for resource in (*self.vaos, *self.programs):
            resource.release()
        self.vaos.clear()
        self.programs.clear()
