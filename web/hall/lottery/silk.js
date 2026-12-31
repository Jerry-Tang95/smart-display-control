// GPU path for wide displays. Parametric sheets, not camera frames or image morphs.
// The shared context only contains generated geometry and a seeded grain texture.
(() => {
  "use strict";
  const G = window.Guangda;
  const head = `#version 300 es
    precision highp float;
    precision highp int;
    uniform float t;
    uniform vec2 viewport;
    uniform vec2 anchor;
    uniform vec2 pull;
    uniform vec3 landing;
    uniform float tint;
    const float pi = 3.14159265;
    const float tau = 6.28318530;
    float ramp(float a, float b) { return smoothstep(a,b,t); }
    float hash(float n) { return fract(sin(n * 12.985 + 1.17) * 437.5412); }
  `;
  const grain = `
    uniform sampler2D silk;
    float noise(vec2 uv) { return texture(silk,uv).r - .5; }
    float weave(vec2 uv) {
      float fibre = noise(uv * vec2(.55,.019)) + .62 * noise(uv * vec2(1.78,.058));
      return fibre + .35 * noise(uv * vec2(3.,.91));
    }
  `;
  const petalVertex = head + `
    out vec3 n;
    out vec3 pos;
    out vec2 sampleUV;
    out float seed;
    uniform int material;
    uniform int columns;
    uniform int rows;
    vec3 camera(vec3 v) {
      return vec3(v.x, .652 * v.y + .758 * v.z, -.758 * v.y + .652 * v.z);
    }
    // The sides unfold after the central rib. The lip curls past the tangent,
    // leaving both the inner and outer surfaces visible near the tips.
    vec3 shape(float i, float s, float u) {
      float v = .5 - .5 * cos(u*pi);
      float bell = max(.0,sin(pi*v));
      float a = tau * i / 5. + .055 + .036 * sin(t*5.5) - .51 * (1. - ramp(.52,1.69));
      float delay = .053 * mod(i * 3. + 1. + step(.0,pull.x) * 2.,5.);
      float f = smoothstep(.53+delay,.53+delay+.705,t);
      float open = f + .12*sin(pi*f) - .028*sin(pi*ramp(1.34,1.74));
      float k = cos(a);
      float width = sqrt(max(.0,1.-pow(v,3.2))) * (.82-.032*k);
      float side = s*width;
      float roll = (.21-.13*k)*pow(v,4.);
      float height = mix(1.06*v, (.52+.13*k)*v+.31*bell-roll,open);
      height += bell*(.071*s*s + .041*s + .049*sin(4.*s+2.3*i+v*3.) + .014*cos(7.*s-4.*v));
      float radial = v * mix(.081,1.01+.051*cos(i*3.),open) + .131*bell + .037*s*bell;
      float b = a + side + .14*v*open + .042*sin(8.*v+i);
      return camera(vec3(sin(b)*radial,cos(b)*radial,height));
    }
    vec3 filament(float i, float s, float v) {
      float a = 2.4 * i + .13 * sin(t*4.8);
      float q = smoothstep(.82+.18*hash(i),1.37+.14*hash(56.+i),t);
      float h = (.44+.24*hash(i+17.)) * q;
      float spread = (.10 + .23*hash(31.+i)) * q;
      float x = cos(a)*spread, y = sin(a)*spread;
      float d = .0125 + .0075 * hash(i+16.);
      float k = s * tau;
      vec3 result;
      if (material == 1) {
        float r = .0042 * (1. - .46*v);
        result = vec3(x*v*v + r*cos(k),y*v*v + r*sin(k),h*v);
      } else {
        float w = sin(pi*v);
        result = vec3(x+d*w*cos(k), y+d*w*sin(k), h+cos(pi*v)*d*1.38);
      }
      return camera(result + vec3(.0,.0,.051));
    }
    vec3 vertex(float i, float s, float v) {
      return material == 0 ? shape(i,s,v) : filament(i,s,v);
    }
    void main() {
      float i = float(gl_InstanceID);
      float s = float(gl_VertexID % (columns+1)) / float(columns);
      float v = float(gl_VertexID / (columns+1)) / float(rows);
      if (material == 0) s = s*2.-1.;
      vec3 p = vertex(i,s,v);
      vec3 ds = vertex(i,s+.002,v) - vertex(i,s-.002,v);
      vec3 dv = vertex(i,s,min(1.,v+.002)) - vertex(i,s,max(.0,v-.002));
      n = normalize(cross(ds,dv)+vec3(0.,0.,1.e-12));
      sampleUV=vec2(s,v);
      seed=i;
      pos=p;
      float f = ramp(.49,1.39);
      float settle = ramp(1.65,2.23);
      float radius = mix(.034 + .425*f + .025*sin(pi*ramp(1.46,1.82)),landing.z,settle);
      vec2 aspect = min(viewport.x,viewport.y)/viewport;
      vec2 center = mix(vec2(pull.x*.05*(1.-f),.088-.22*f),landing.xy,settle);
      center.y+=sin(pi*settle)*.105;
      float w = 1. - p.z * .213;
      gl_Position = vec4(center*w + p.xy*aspect*radius*2.,-.42*p.z,w);
    }
  `;
  const petalFragment = head + grain + `
    in vec3 n;
    in vec3 pos;
    in vec2 sampleUV;
    in float seed;
    uniform int material;
    out vec4 color;
    void main() {
      float s = sampleUV.x, u = sampleUV.y;
      vec3 N = normalize(n);
      if(N.z<0.) N=-N;
      vec3 light = normalize(vec3(-.38,.81,.54));
      vec3 eye = normalize(vec3(0.,0.,4.2)-pos);
      float lambert = dot(N,light);
      float shine = pow(max(.0,dot(N,normalize(eye+light))),19.);
      float rim = pow(max(.0,1.-abs(dot(N,eye))),3.);
      float spot = max(0., 1. - length(pos-vec3(.0,.08,.04))*1.94);
      vec3 gold=vec3(.99,.52,.08) + vec3(.38,.62,.52)*(.24+.7*lambert+.61*shine);
      if (material>0) {
        float glint = noise(7.*sampleUV);
        float glow = .36 + .64*abs(lambert) + .6*shine + .47*rim + glint*.31;
        color = vec4(gold*glow + spot*vec3(.91,.49,.17),1.);
        return;
      }
      vec2 uv = vec2(s*(.3+.44*u)+.039*sin(u*6.+seed*.77)+.007*sin(12.*u+s*3.1),u);
      float strand = weave(uv);
      float velvet = noise(gl_FragCoord.xy/512.);
      float fold = noise(uv * vec2(.045,.007));
      float bend = .5+.5*cos(uv.x*26.+1.2*u);
      float diffuse = .58 + .26*lambert + .18*fold + .089*bend + .23*strand + .057*velvet;
      float occlusion = .67+.33*smoothstep(.05,.61,u);
      float lip = 1.-smoothstep(.006,.098,1.-u);
      vec3 petal = mix(vec3(.75,.009,.005),vec3(.88,.037,.02),tint);
      vec3 base = petal*diffuse*occlusion;
      float silkShine = (.03+.062*abs(lambert) + .39*shine + .28*rim + .16*lip) *
        (.69+.43*strand+.35*fold) * (.5+.5*smoothstep(.19,.64,u));
      base += silkShine*vec3(1.25,.62,.55) + vec3(.23,.077,.022)*rim;
      base += vec3(.86,.34,.043)*spot*spot;
      float dist = min((1.-abs(s))/max(.00001,fwidth(s)),(1.-u)/max(.00001,fwidth(u)));
      float edge = (1.-smoothstep(.55,2.1,dist)) * smoothstep(.22,.48,u);
      base = mix(base,gold+.19*vec3(1.,1.,.86)*sin(21.*u+seed+7.*t),edge);
      base += (1.-smoothstep(.6,11.,dist))*vec3(.18,.065,.014);
      color=vec4(base,1.);
    }
  `;
  // A rolling hem of variable width. The centre is the same curve used by
  // the CSS cutout on the paper, including on portrait and left-hand screens.
  const plane = head + `
    out vec2 uv;
    void main(){
      vec2 xy=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
      uv=vec2(xy.x,1.-xy.y);
      gl_Position=vec4(xy*2.-1.,.0,1.);
    }
  `;
  const sweep = head + grain + `
    in vec2 uv;
    out vec4 color;
    uniform float spine;
    uniform float wave;
    uniform float rise;
    void main(){
      float v=uv.y;
      float u=anchor.x<.5 ? 1.-uv.x : uv.x;
      float bend = .43*(v-.5)+.093*sin(v*5.7-3.25+.64*t);
      float center = mix(max(anchor.x,1.-anchor.x),spine+wave*bend,rise);
      float h = .005+wave*(.111+.045*cos(6.9*v+.93*t)+.061*sin(12.*v+3.*t));
      float dist=(u-center)/h;
      float outside=abs(dist);
      float extent=abs(v-anchor.y) / (rise*1.36+.01);
      if(outside>2.3 || extent>1.) discard;
      float twist = .42*sin(v*7.4+2.1*t);
      float s=dist*.5+.5;
      float thread=s+.18*sin(v*7.9+dist*1.3+3.5*t)*s*(1.-s);
      float surface=weave(vec2(thread*.71,v*1.1))+.23*noise(uv*viewport/512.);
      float fold = .51+.49*cos((dist+twist)*3.7+sin(v*9.1+3.8*t));
      float shiny = pow(fold,4.);
      float roll = .5+.5*sin(11.*v-dist*2.3+4.1*t);
      float diffuse = .42+.51*fold+.17*surface+.21*roll;
      vec3 silkColor=vec3(.94,.044,.015)*diffuse + vec3(.26,.124,.088)*shiny*(.68+surface);
      float hem=abs(outside-1.)*h*viewport.x;
      vec3 gold=vec3(1.,.56,.21)+vec3(.17,.39,.44)*roll;
      float trim=abs(thread-.5+.165*sin(v*6.+t*3.1))*h*viewport.x;
      silkColor=mix(silkColor,gold*.9,1.-smoothstep(.0,.95,trim));
      silkColor=mix(silkColor,gold,1.-smoothstep(.8,2.5,hem));
      float gleam=exp(-hem*.055)*(.15+.61*pow(roll,6.));
      silkColor+=gold*gleam;
      float a=1.-smoothstep(1.,1.+1.5/(viewport.x*h),outside);
      float haze=.56*exp(-hem*.022)*(1.-smoothstep(1.3,2.3,outside));
      float alpha=max(haze,a)*(1.-smoothstep(.76,1.,extent))*ramp(.0,.079);
      color=vec4(mix(vec3(.22,.017,.0)+gold*gleam,a*silkColor,a)*alpha,alpha);
    }
  `;
  const sparks = head + `
    out float strength;
    void main() {
      float i=float(gl_VertexID),q=ramp(.49,1.39),end=ramp(1.65,2.23);
      vec2 aspect=min(viewport.x,viewport.y)/viewport;
      vec2 center=mix(vec2(pull.x*.05*(1.-q),.088-.22*q),landing.xy,end);
      center.y+=sin(pi*end)*.105;
      float a=i*2.4+t*.47;
      float d=(.075+.74*hash(i))*(.96-.82*ramp(.0,.62)+1.96*ramp(.59,2.1));
      vec2 p=vec2(sin(a),cos(a))*d + vec2(.0,.32*ramp(.52,2.13));
      float scale=min(viewport.x,viewport.y);
      gl_PointSize=scale*(.006+.037*pow(hash(i+3.),4.));
      strength=.33+.53*pow(.5+.5*cos(i+8.*t),2.);
      if (i==.0) {
        p=vec2(0.,.18*q);
        gl_PointSize = scale*(.18+.22*q-.23*end);
        strength = .72-.17*q+.34*end;
      }
      gl_Position=vec4(center+p*aspect,.0,1.);
    }
  `;
  const sparkColor = head + `
    in float strength;
    out vec4 color;
    void main() {
      float d=length(gl_PointCoord-.5);
      color=vec4(1.,.59,.19, strength*(exp(-d*10.)+.86*exp(-d*36.)));
    }
  `;

  function setup(canvas, gl) {
    const programs = new Map();
    function link(vertex, fragment) {
      const program = gl.createProgram();
      for (const [type, source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        gl.attachShader(program, shader);
        gl.deleteShader(shader);
      }
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error("Unsupported effects");
      const uniforms = {};
      for (let i=0; i<gl.getProgramParameter(program,gl.ACTIVE_UNIFORMS); i++) {
        const u = gl.getActiveUniform(program,i);
        uniforms[u.name] = gl.getUniformLocation(program,u.name);
      }
      programs.set(program,uniforms);
      return program;
    }
    const petals = link(petalVertex,petalFragment), ribbon = link(plane,sweep), light = link(sparks,sparkColor);
    function mesh(w,h) {
      const buffer = gl.createBuffer(), indices = new Uint16Array(w*h*6);
      let i = 0;
      for (let y=0; y<h; y++) {
        for (let x=0; x<w; x++) {
          const j = y*(w+1)+x;
          indices.set([j,j+1,j+w+1,j+1,j+w+2,j+w+1],i);
          i+=6;
        }
      }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,buffer);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);
      return (u, material, count) => {
        gl.uniform1i(u.material,material);
        gl.uniform1i(u.columns,w);
        gl.uniform1i(u.rows,h);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,buffer);
        gl.drawElementsInstanced(gl.TRIANGLES,indices.length,gl.UNSIGNED_SHORT,0,count);
      };
    }
    const leaf=mesh(54,70), stem=mesh(8,17), head=mesh(12,10);
    const fibers = new Uint8Array(512*512);
    let seed = 273;
    for (let i=0; i<fibers.length; i++) {
      seed = (seed*1664525+1013904223)>>>0;
      fibers[i] = seed>>>24;
    }
    gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,512,512,0,gl.RED,gl.UNSIGNED_BYTE,fibers);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    const size = (w,h) => {
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width=w;
        canvas.height=h;
      }
      gl.viewport(0,0,w,h);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    };
    function activate(program,t,pull,landing) {
      const u = programs.get(program);
      gl.useProgram(program);
      gl.uniform1f(u.t,t);
      gl.uniform2f(u.viewport,canvas.width,canvas.height);
      if (u.pull) gl.uniform2f(u.pull,pull.x,pull.y);
      if (u.landing) gl.uniform3fv(u.landing,landing);
      return u;
    }
    return {
      canvas, size, lost: () => gl.isContextLost(),
      sweep(t,origin,spine,wave,rise) {
        gl.disable(gl.DEPTH_TEST);
        gl.disable(gl.BLEND);
        const u=activate(ribbon,t);
        gl.uniform2f(u.anchor,origin.x,origin.y);
        gl.uniform1f(u.spine,spine);
        gl.uniform1f(u.wave,wave);
        gl.uniform1f(u.rise,rise);
        gl.drawArrays(gl.TRIANGLES,0,3);
      },
      flower(t,style,pull,landing=[0,0,.1]) {
        if (t > .45) {
          gl.enable(gl.DEPTH_TEST);
          gl.disable(gl.BLEND);
          const u=activate(petals,t,pull,landing);
          gl.uniform1f(u.tint,({kapok:.53,silk:.98,moon:.12,window:.38})[style]);
          leaf(u,0,5);
          if (t>.8) {
            stem(u,1,39);
            head(u,2,39);
          }
        }
        gl.disable(gl.DEPTH_TEST);
        gl.enable(gl.BLEND);
        // Store premultiplied highlights so fading gold never becomes a dark
        // speck on the light paper behind the canvas.
        gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
        activate(light,t,pull,landing);
        gl.drawArrays(gl.POINTS,0,94);
      },
    };
  }
  let engine;
  G.packetLight = function () {
    if (engine !== undefined) return engine && !engine.lost() ? engine : null;
    engine = null;
    const canvas = document.createElement("canvas");
    let gl;
    try {
      gl = canvas.getContext("webgl2",{antialias:true,alpha:true,premultipliedAlpha:true,
        failIfMajorPerformanceCaveat:true, powerPreference:"low-power"});
      if (gl) {
        engine = setup(canvas, gl);
        canvas.addEventListener("webglcontextlost", () => { engine = null; });
        canvas.setAttribute("aria-hidden","true");
      }
    } catch {
      gl?.getExtension("WEBGL_lose_context")?.loseContext();
    }
    return engine;
  };
  // Compile before the first touch. Do not request a graphics context for a
  // disabled activity or a visitor who asked for reduced motion.
  let scheduled = false;
  G.warmLottery = () => {
    if (scheduled || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    scheduled = true;
    const warm = () => {
      const gpu = G.packetLight();
      if (!gpu || gpu.canvas.isConnected) return;
      gpu.size(16,16);
      gpu.sweep(.5,{x:.93,y:.69},.4,.7,1);
      gpu.flower(1.4,"kapok",{x:0,y:0});
      gpu.size(1,1);
    };
    if (window.requestIdleCallback) requestIdleCallback(warm, {timeout:900});
    else setTimeout(warm,70);
  };
})();
