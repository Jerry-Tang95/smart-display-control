// Offline reference sculpture. All rotations operate on the supplied 3D geometry.
(() => {
  "use strict";
  const G=window.Guangda;
  const vert=`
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
  const frag=`
    precision highp float;
    varying vec3 local;
    varying vec3 vnormal;
    uniform int layer;
    uniform float fade;
    void main(){
      vec3 n=normalize(vnormal);
      if(n.z<0.)n=-n;
      vec3 key=normalize(vec3(-0.64,0.88,0.58));
      float light=clamp((dot(key,n)+.14)/1.14,.0,1.);
      float fill=max(0.,dot(normalize(vec3(.85,.24,-.3)),n));
      float gleam=pow(max(0.,dot(normalize(key+vec3(0.,0.,1.)),n)),18.);
      float rim=pow(1.-n.z,2.);
      vec3 cool=vec3(.23,.37,.36), bright=vec3(1.,.97,.86);
      if(layer==1){cool=vec3(.44,.23,.09);bright=vec3(1.,.82,.46);}
      vec3 color=mix(cool,bright,sqrt(light))+.5*fill*vec3(.98,.82,.57)+.1*gleam+.19*rim;
      float alpha=fade;
      if(layer==2){
        color=vec3(.49,.91,.87)*(.45+.38*light+.42*rim);
        alpha+=.32*rim;
      }
      // Subtle fade at the open inferior neck crop.
      alpha*=smoothstep(-143.,-103.,local.y);
      gl_FragColor=vec4(color,alpha);
    }`;
  function geometry({n,vertices,id}){
    const bytes=Uint8Array.from(atob(vertices),ch=>ch.charCodeAt(0));
    const coords=Float32Array.from(new Int16Array(bytes.buffer,0,n*3),v=>v/100);
    const indices=new Uint16Array(bytes.buffer,n*6);
    // Weld duplicate seam vertices so that directional light crosses triangle boundaries.
    const all=new Map(), alias=[];
    for(let i=0;i<n;i++){
      const key=coords.slice(i*3,i*3+3).join("/");
      if(!all.has(key))all.set(key,i);
      alias.push(all.get(key));
    }
    for(let i=0;i<indices.length;i++)indices[i]=alias[indices[i]];
    const norms=new Float32Array(n*3);
    const neighbor=Array.from({length:n},()=>new Set());
    for(let f=0;f<indices.length;f+=3){
      const a=indices[f],b=indices[f+1],c=indices[f+2];
      neighbor[a].add(b).add(c);neighbor[b].add(c).add(a);neighbor[c].add(a).add(b);
    }
    const soften=(arr,weight)=>{
      const previous=arr.slice();
      neighbor.forEach((set,i)=>{
        if(!set.size)return;
        for(let k=0;k<3;k++){
          let sum=0;
          set.forEach(j=>sum+=previous[3*j+k]);
          arr[i*3+k]+=weight*(sum/set.size-arr[i*3+k]);
        }
      });
    };
    if(id==="FJ2810"){
      for(let i=0;i<3;i++){soften(coords,.35);soften(coords,-.31)}
    }
    for(let i=0;i<indices.length;i+=3){
      const a=indices[i]*3,b=indices[i+1]*3,c=indices[i+2]*3;
      const ux=coords[b]-coords[a],uy=coords[b+1]-coords[a+1],uz=coords[b+2]-coords[a+2];
      const vx=coords[c]-coords[a],vy=coords[c+1]-coords[a+1],vz=coords[c+2]-coords[a+2];
      const x=uy*vz-uz*vy,y=uz*vx-ux*vz,z=ux*vy-uy*vx;
      const len=Math.hypot(x,y,z)||1;
      for(const j of [a,b,c]){norms[j]+=x/len;norms[j+1]+=y/len;norms[j+2]+=z/len}
    }
    function unit(){
      for(let i=0;i<norms.length;i+=3){
        const len=Math.hypot(norms[i],norms[i+1],norms[i+2])||1;
        norms[i]/=len;norms[i+1]/=len;norms[i+2]/=len;
      }
    }
    unit();soften(norms,id==="FJ2810"?.38:.18);unit();
    return {coords,norms,indices};
  }
  function renderer(canvas,model){
    const gl=canvas.getContext("webgl",{alpha:true,antialias:true,premultipliedAlpha:false});
    if(!gl)throw Error("WebGL unavailable");
    const program=gl.createProgram();
    for(const [type,source] of [[gl.VERTEX_SHADER,vert],[gl.FRAGMENT_SHADER,frag]]){
      const shader=gl.createShader(type);
      gl.shaderSource(shader,source);gl.compileShader(shader);
      if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program,shader);gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const at=name=>gl.getAttribLocation(program,name), uni=name=>gl.getUniformLocation(program,name);
    const p=at("pos"),n=at("normal"),r=uni("rot"),s=uni("scale"),l=uni("layer"),f=uni("fade");
    const buffers=[];
    function buffer(data,target=gl.ARRAY_BUFFER){
      const b=gl.createBuffer();buffers.push(b);
      gl.bindBuffer(target,b);gl.bufferData(target,data,gl.STATIC_DRAW);return b;
    }
    const groups={};
    for(const [key,parts] of Object.entries(model)){
      groups[key]=parts.map(part=>{
        const {coords,norms,indices}=geometry(part);
        return [buffer(coords),buffer(norms),buffer(indices,gl.ELEMENT_ARRAY_BUFFER),indices.length];
      });
    }
    gl.enableVertexAttribArray(p);gl.enableVertexAttribArray(n);
    gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.BLEND);gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    function draw(key,layer,fade) {
      gl.uniform1i(l,layer);gl.uniform1f(f,fade);
      for(const [pos,norm,ix,count] of groups[key]){
        gl.bindBuffer(gl.ARRAY_BUFFER,pos);gl.vertexAttribPointer(p,3,gl.FLOAT,false,0,0);
        gl.bindBuffer(gl.ARRAY_BUFFER,norm);gl.vertexAttribPointer(n,3,gl.FLOAT,false,0,0);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ix);gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_SHORT,0);
      }
    }
    return {
      paint({yaw,tilt,zoom,part}){
        const {width:w,height:h}=canvas;
        const factor=zoom*Math.min(h/147,w/124);
        gl.viewport(0,0,w,h);
        gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
        gl.uniform2f(r,yaw,tilt);gl.uniform2f(s,factor/w,factor/h);
        if(part==="surface")draw("surface",0,1);
        else{
          draw(part,1,1);
          gl.clear(gl.DEPTH_BUFFER_BIT);
          // Depth prepass avoids accumulating translucent internal surfaces.
          gl.colorMask(false,false,false,false);draw("surface",2,1);
          gl.colorMask(true,true,true,true);draw("surface",2,.24);
        }
      },
      dispose(){
        buffers.forEach(b=>gl.deleteBuffer(b));gl.deleteProgram(program);
        gl.getExtension("WEBGL_lose_context")?.loseContext();
      }
    };
  }
  G.model=function(canvas,data){
    const scene=renderer(canvas,G.meshes);
    const size=new ResizeObserver(()=>{
      const ratio=Math.min(devicePixelRatio||1,2,1700/Math.max(canvas.clientWidth,canvas.clientHeight,1));
      canvas.width=Math.max(1,Math.round(canvas.clientWidth*ratio));
      canvas.height=Math.max(1,Math.round(canvas.clientHeight*ratio));
      scene.paint(data);
    });
    size.observe(canvas);
    const pointers=new Map();
    let pinch;
    const distance=()=>{
      const [a,b]=[...pointers.values()];return Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY);
    };
    canvas.onpointerdown=e=>{
      canvas.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId,e);
      if(pointers.size===2)pinch=distance();
    };
    canvas.onpointermove=e=>{
      const prev=pointers.get(e.pointerId);
      if(!prev)return;
      pointers.set(e.pointerId,e);
      if(pointers.size===2){
        const d=distance();data.zoom=G.ui.clamp(data.zoom*d/(pinch||1),.7,1.9);pinch=d;
      }else{
        data.yaw+=(e.clientX-prev.clientX)*5/canvas.clientWidth;
        data.tilt=G.ui.clamp(data.tilt-(e.clientY-prev.clientY)*3/canvas.clientHeight,-.75,.75);
      }
      scene.paint(data);
    };
    canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=e=>pointers.delete(e.pointerId);
    return {paint:()=>scene.paint(data),dispose(){size.disconnect();scene.dispose()}};
  };
})();
