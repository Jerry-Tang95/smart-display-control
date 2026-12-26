// Offline reference sculpture. All rotations operate on the supplied 3D geometry.
(() => {
  "use strict";
  const G = window.Guangda;
  const vert = `
    attribute vec3 pos;
    attribute vec3 normal;
    uniform vec2 rot;
    uniform vec2 scale;
    varying vec3 vnormal;
    varying vec3 local;
    vec3 spin(vec3 p) {
      vec2 c=cos(rot), s=sin(rot);
      vec3 v=vec3(c.x*p.x+s.x*p.z, p.y, c.x*p.z-s.x*p.x);
      return vec3(v.x, c.y*v.y+s.y*v.z, c.y*v.z-s.y*v.y);
    }
    void main(){
      vec3 pt=spin(pos);
      local=pos;
      vnormal=spin(normal);
      gl_Position=vec4(pt.xy*scale,-pt.z/240.,1.);
    }`;
  const frag = `
    precision highp float;
    varying vec3 local;
    varying vec3 vnormal;
    uniform int layer;
    uniform float fade;
    uniform float bandwidth;
    void main(){
      vec3 n=normalize(vnormal);
      if(n.z<0.)n=-n;
      vec3 key=normalize(vec3(-0.66,0.83,0.74));
      float light=clamp((dot(key,n)+.22)/1.22,.0,1.);
      float fill=max(0.,dot(normalize(vec3(.85,.24,-.3)),n));
      float gleam=pow(max(0.,dot(normalize(key+vec3(0.,0.,1.)),n)),18.);
      float rim=pow(1.-n.z,2.);
      vec3 cool=vec3(.055,.19,.20), bright=vec3(.78,.92,.83);
      if(layer==1){cool=vec3(.55,.24,.08);bright=vec3(1.,.83,.49);}
      vec3 color=mix(cool,bright,pow(light,.86))+.64*fill*vec3(1.,.81,.53)+.12*gleam+.22*rim;
      float alpha=fade;
      if(layer==2){
        float line=pow(.5+.5*cos(local.y*1.35),9.);
        color=vec3(.51,.90,.88)*(.50+.36*light+.39*rim);
        alpha+=.45*rim+.045*line;
      }
      if(layer==3){
        color=vec3(.37,.79,.73)*(.24+.6*light+.43*rim);
      }
      if(layer==0){
        color=mix(color,vec3(.96,.78,.56)*(.24+.76*light),.26);
        color+=vec3(.02,.09,.08)*pow(1.-n.z,1.1);
        color+=vec3(.9,.67,.33)*pow(max(0.,dot(n,normalize(vec3(.98,.44,.05)))),8.)*.42;
        if(bandwidth>0.){
          // Contours are a surface treatment, anchored to the 3D vertices.
          float phase=local.y+.14*local.z+.0018*local.x*local.x;
          float line=smoothstep(.81,.995,cos(phase*1.36));
          float ring=smoothstep(.975,1.,cos(phase*.272));
          float points=smoothstep(.956,.997,cos(local.x*1.75))*line;
          color=vec3(.012,.083,.092)+vec3(.13,.49,.46)*pow(light,.84)+.32*fill*vec3(1.,.67,.39);
          color+=vec3(.3,.83,.85)*(.2*line+.26*ring+.55*points)*bandwidth*(.45+.5*n.z);
          color+=vec3(.9,.69,.36)*(.52*rim+.23*gleam+1.2*pow(max(0.,dot(n,normalize(vec3(.99,.5,.08)))),7.));
        }
      }
      if(layer==4){
        // Carved irises stay in object space when the bust is turned.
        vec2 eye=vec2(abs(local.x)-31.9,local.y-18.9);
        float d=length(eye);
        float ring=smoothstep(2.1,3.,d)*(1.-smoothstep(4.5,5.7,d));
        vec3 iris=vec3(.068,.15,.14)+ring*vec3(.27,.29,.18);
        vec3 stone=vec3(.82,.91,.82)*(.6+.4*light);
        color=mix(iris,stone,smoothstep(5.4,5.9,d))*(1.-.4*smoothstep(0.,5.,eye.y));
        color+=.69*pow(max(0.,dot(normalize(key+vec3(0.,0.,1.)),n)),155.);
        if(bandwidth>0.)color=color*vec3(.34,.59,.63)+vec3(.01,.046,.04)+ring*vec3(.08,.06,.02);
      }
      alpha*=smoothstep(-133.,-100.,local.y);
      gl_FragColor=vec4(color,alpha);
    }`;
  function geometry({ n, vertices, id }) {
    const bytes = Uint8Array.from(atob(vertices), (ch) => ch.charCodeAt(0));
    const coords = Float32Array.from(new Int16Array(bytes.buffer, 0, n * 3), (v) => v / 100);
    const indices = new Uint16Array(bytes.buffer, n * 6);
    // Weld duplicate seam vertices so that directional light crosses triangle boundaries.
    const all = new Map(),
      alias = [];
    for (let i = 0; i < n; i++) {
      const key = coords.slice(i * 3, i * 3 + 3).join("/");
      if (!all.has(key)) all.set(key, i);
      alias.push(all.get(key));
    }
    for (let i = 0; i < indices.length; i++) indices[i] = alias[indices[i]];
    const norms = new Float32Array(n * 3);
    const neighbor = Array.from({ length: n }, () => new Set());
    for (let f = 0; f < indices.length; f += 3) {
      const a = indices[f],
        b = indices[f + 1],
        c = indices[f + 2];
      neighbor[a].add(b).add(c);
      neighbor[b].add(c).add(a);
      neighbor[c].add(a).add(b);
    }
    const soften = (arr, weight) => {
      const previous = arr.slice();
      neighbor.forEach((set, i) => {
        if (!set.size) return;
        for (let k = 0; k < 3; k++) {
          let sum = 0;
          set.forEach((j) => (sum += previous[3 * j + k]));
          arr[i * 3 + k] += weight * (sum / set.size - arr[i * 3 + k]);
        }
      });
    };
    if (id === "FJ2810") {
      for (let i = 0; i < 3; i++) {
        soften(coords, 0.35);
        soften(coords, -0.31);
      }
    }
    for (let i = 0; i < indices.length; i += 3) {
      const a = indices[i] * 3,
        b = indices[i + 1] * 3,
        c = indices[i + 2] * 3;
      const ux = coords[b] - coords[a],
        uy = coords[b + 1] - coords[a + 1],
        uz = coords[b + 2] - coords[a + 2];
      const vx = coords[c] - coords[a],
        vy = coords[c + 1] - coords[a + 1],
        vz = coords[c + 2] - coords[a + 2];
      const x = uy * vz - uz * vy,
        y = uz * vx - ux * vz,
        z = ux * vy - uy * vx;
      const len = Math.hypot(x, y, z) || 1;
      for (const j of [a, b, c]) {
        norms[j] += x / len;
        norms[j + 1] += y / len;
        norms[j + 2] += z / len;
      }
    }
    function unit() {
      for (let i = 0; i < norms.length; i += 3) {
        const len = Math.hypot(norms[i], norms[i + 1], norms[i + 2]) || 1;
        norms[i] /= len;
        norms[i + 1] /= len;
        norms[i + 2] /= len;
      }
    }
    unit();
    soften(norms, id === "FJ2810" ? 0.38 : id === "bust" ? 0.6 : 0.18);
    unit();
    return { coords, norms, indices };
  }
  function eyes() {
    const coords = [],
      norms = [],
      indices = [];
    for (const side of [-1, 1]) {
      for (let i = 0; i <= 32; i++)
        for (let j = 0; j <= 48; j++) {
          const u = (i / 32 - 0.5) * Math.PI,
            v = (j / 24) * Math.PI;
          const x = Math.cos(u) * Math.cos(v),
            y = Math.sin(u),
            z = Math.cos(u) * Math.sin(v);
          const k = coords.length / 3;
          coords.push(side * 31.9 + x * 13.1, 18.5 + y * 13.1, 70 + z * 13.1);
          norms.push(x, y, z);
          if (i < 32 && j < 48) indices.push(k, k + 49, k + 1, k + 1, k + 49, k + 50);
        }
    }
    return {
      coords: new Float32Array(coords),
      norms: new Float32Array(norms),
      indices: new Uint16Array(indices),
    };
  }
  function renderer(canvas, model, software) {
    const meshes = Object.fromEntries(
      Object.entries(model).map(([key, parts]) => [
        key,
        parts.map((part) => (part.geometry ??= geometry(part))),
      ]),
    );
    meshes.portrait = [(G.sculpture.geometry ??= geometry(G.sculpture))];
    meshes.eyes = [eyes()];
    const gl =
      !software && canvas.getContext("webgl", { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) return G.software(canvas, meshes);
    const program = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, vert],
      [gl.FRAGMENT_SHADER, frag],
    ]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const at = (name) => gl.getAttribLocation(program, name),
      uni = (name) => gl.getUniformLocation(program, name);
    const p = at("pos"),
      n = at("normal"),
      r = uni("rot"),
      s = uni("scale"),
      l = uni("layer"),
      f = uni("fade");
    const bandwidth = uni("bandwidth");
    const buffers = [];
    function buffer(data, target = gl.ARRAY_BUFFER) {
      const b = gl.createBuffer();
      buffers.push(b);
      gl.bindBuffer(target, b);
      gl.bufferData(target, data, gl.STATIC_DRAW);
      return b;
    }
    const groups = {};
    for (const [key, parts] of Object.entries(meshes)) {
      groups[key] = parts.map(({ coords, norms, indices }) => {
        return [buffer(coords), buffer(norms), buffer(indices, gl.ELEMENT_ARRAY_BUFFER), indices.length];
      });
    }
    gl.enableVertexAttribArray(p);
    gl.enableVertexAttribArray(n);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    function draw(key, layer, fade) {
      gl.uniform1i(l, layer);
      gl.uniform1f(f, fade);
      for (const [pos, norm, ix, count] of groups[key]) {
        gl.bindBuffer(gl.ARRAY_BUFFER, pos);
        gl.vertexAttribPointer(p, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, norm);
        gl.vertexAttribPointer(n, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ix);
        gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, 0);
      }
    }
    return {
      paint({ yaw, tilt, zoom, part, context, contours }) {
        const { width: w, height: h } = canvas;
        const factor = zoom * Math.min(h / 147, w / 124);
        gl.viewport(0, 0, w, h);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.uniform2f(r, yaw, tilt);
        gl.uniform2f(s, factor / w, factor / h);
        gl.uniform1f(bandwidth, contours ? Math.min(factor / 4, 1) : 0);
        if (part === "surface") {
          gl.colorMask(false, false, false, false);
          draw("portrait", 0, 1);
          gl.colorMask(true, true, true, true);
          draw("portrait", 0, 1);
          draw("eyes", 4, 1);
        } else {
          if (context > 0) {
            const surroundings = ["reference", "upper", "lower", "cheek"].filter((key) => key !== part);
            gl.colorMask(false, false, false, false);
            surroundings.forEach((key) => draw(key, 3, 1));
            gl.colorMask(true, true, true, true);
            surroundings.forEach((key) => draw(key, 3, 0.65 * context));
            gl.clear(gl.DEPTH_BUFFER_BIT);
          }
          draw(part, 1, 1);
          gl.clear(gl.DEPTH_BUFFER_BIT);
          // Depth prepass avoids accumulating translucent internal surfaces.
          gl.colorMask(false, false, false, false);
          draw("surface", 2, 1);
          gl.colorMask(true, true, true, true);
          draw("surface", 2, 0.11);
        }
      },
      dispose() {
        buffers.forEach((b) => gl.deleteBuffer(b));
        gl.deleteProgram(program);
        gl.getExtension("WEBGL_lose_context")?.loseContext();
      },
    };
  }
  G.model = function (canvas, data, software = false) {
    const scene = renderer(canvas, G.meshes, software);
    canvas.dataset.renderer = scene.software ? "cpu" : "webgl";
    const size = new ResizeObserver(() => {
      const ratio = Math.min(
        devicePixelRatio || 1,
        2,
        (scene.software ? 780 : 1800) / Math.max(canvas.clientWidth, canvas.clientHeight, 1),
      );
      canvas.width = Math.max(1, Math.round(canvas.clientWidth * ratio));
      canvas.height = Math.max(1, Math.round(canvas.clientHeight * ratio));
      scene.paint(data);
    });
    size.observe(canvas);
    const pointers = new Map();
    let animation = 0;
    function paint() {
      cancelAnimationFrame(animation);
      animation = requestAnimationFrame(() => scene.paint(data));
    }
    function transition(from) {
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) return paint();
      cancelAnimationFrame(animation);
      const target = { ...data },
        start = performance.now();
      const angle = target.yaw - from.yaw;
      const shortest = Math.atan2(Math.sin(angle), Math.cos(angle));
      const animate = (at) => {
        const t = G.ui.clamp((at - start) / 440, 0, 1),
          progress = t * t * (3 - 2 * t);
        data.yaw = from.yaw + shortest * progress;
        data.tilt = from.tilt + (target.tilt - from.tilt) * progress;
        data.zoom = from.zoom + (target.zoom - from.zoom) * progress;
        scene.paint(data);
        if (t < 1) animation = requestAnimationFrame(animate);
      };
      animation = requestAnimationFrame(animate);
    }
    let pinch;
    const distance = () => {
      const [a, b] = [...pointers.values()];
      return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
    };
    canvas.onpointerdown = (e) => {
      cancelAnimationFrame(animation);
      canvas.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, e);
      if (pointers.size === 2) pinch = distance();
    };
    canvas.onpointermove = (e) => {
      const prev = pointers.get(e.pointerId);
      if (!prev) return;
      pointers.set(e.pointerId, e);
      if (pointers.size === 2) {
        const d = distance();
        data.zoom = G.ui.clamp((data.zoom * d) / (pinch || 1), 0.7, 1.9);
        pinch = d;
      } else {
        data.yaw += ((e.clientX - prev.clientX) * 5) / canvas.clientWidth;
        data.tilt = G.ui.clamp(
          data.tilt - ((e.clientY - prev.clientY) * 3) / canvas.clientHeight,
          -0.75,
          0.75,
        );
      }
      paint();
    };
    canvas.onlostpointercapture =
      canvas.onpointercancel =
      canvas.onpointerup =
        (e) => pointers.delete(e.pointerId);
    return {
      paint,
      transition,
      dispose() {
        cancelAnimationFrame(animation);
        size.disconnect();
        scene.dispose();
      },
    };
  };
})();
