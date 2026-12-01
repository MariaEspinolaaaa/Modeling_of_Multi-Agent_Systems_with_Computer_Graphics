const glCanvas = document.getElementById("glcanvas");
const info = document.getElementById("info");

let gl, program, quad;
let width = 0, height = 0;
let cages = [], paths = [], entrances = [], guards = [], animals = [];
let stats = {};
const STEP_TIME = 300; // milliseconds between simulation steps

// Colors (r, g, b, a)
const COLORS = {
  path: [0.25, 0.25, 0.25, 1],
  cage: [0.35, 0.55, 0.3, 1],
  entrance: [0.9, 0.9, 0.9, 1],
  animal: [0.2, 0.5, 1.0, 1],
  green: [0.1, 0.9, 0.2, 1],
  yellow: [1.0, 0.85, 0.0, 1],
  red: [1.0, 0.15, 0.15, 1],
};

const colorVertex = `#version 300 es
in vec2 a_position;
uniform vec2 u_translation;
uniform vec2 u_scale;
void main() {
  vec2 p = a_position * u_scale + u_translation;
  gl_Position = vec4(p,0.0,1.0);
}`;
const colorFragment = `#version 300 es
precision mediump float;
uniform vec4 u_color;
out vec4 outColor;
void main(){ outColor=u_color; }`;

function shader(type, source) {
  const s = gl.createShader(type);
  gl.shaderSource(s, source);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
    throw new Error(gl.getShaderInfoLog(s));
  return s;
}
function makeProgram(vs, fs) {
  const p = gl.createProgram();
  gl.attachShader(p, shader(gl.VERTEX_SHADER, vs));
  gl.attachShader(p, shader(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS))
    throw new Error(gl.getProgramInfoLog(p));
  return p;
}

function makeQuad() {
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([
    -1,-1,  1,-1,  -1,1,
    -1,1,   1,-1,   1,1
  ]), gl.STATIC_DRAW);
  const pos = gl.getAttribLocation(program, "a_position");
  gl.enableVertexAttribArray(pos);
  gl.vertexAttribPointer(pos,2,gl.FLOAT,false,0,0);
  return vao;
}

function resize() {
  const dpr = devicePixelRatio || 1;
  glCanvas.width = innerWidth*dpr;
  glCanvas.height = innerHeight*dpr;
  glCanvas.style.width = innerWidth+"px";
  glCanvas.style.height = innerHeight+"px";
  gl.viewport(0,0,glCanvas.width,glCanvas.height);
}

// Grid cell (x, z) -> clip space, keeping the cells square
function project(x, z) {
  const cell = Math.min(1.8 / width * (innerHeight / innerWidth), 1.8 / height);
  const sx = cell * innerWidth / innerHeight;
  return {
    x: (x - (width - 1) / 2) * sx,
    y: (z - (height - 1) / 2) * cell,
    sx: sx / 2, sy: cell / 2,
  };
}

function drawSquare(x, z, color, size) {
  const p = project(x, z);
  gl.uniform2f(gl.getUniformLocation(program,"u_translation"), p.x, p.y);
  gl.uniform2f(gl.getUniformLocation(program,"u_scale"), p.sx*size, p.sy*size);
  gl.uniform4fv(gl.getUniformLocation(program,"u_color"), color);
  gl.drawArrays(gl.TRIANGLES,0,6);
}

function draw() {
  gl.clearColor(0.07,0.07,0.07,1);
  gl.clear(gl.COLOR_BUFFER_BIT);
  gl.useProgram(program);
  gl.bindVertexArray(quad);

  for (const p of paths) drawSquare(p.x, p.z, COLORS.path, 0.95);
  for (const c of cages) drawSquare(c.x, c.z, COLORS.cage, 0.95);
  for (const e of entrances) drawSquare(e.x, e.z, COLORS.entrance, 0.95);
  for (const g of guards) drawSquare(g.x, g.z, COLORS[g.color], 0.6);
  for (const a of animals) drawSquare(a.x, a.z, COLORS.animal, 0.7);

  const status = stats.running ? "Running" : "Simulation stopped";
  info.textContent = `${status} | Step: ${stats.step} | Animals: ${stats.active} | ` +
    `Spawned: ${stats.spawned} | Arrived: ${stats.arrived}`;
}

async function getJSON(url) {
  const response = await fetch(url);
  return response.json();
}

async function update() {
  if (stats.running) await fetch("/update");
  guards = (await getJSON("/getGuards")).positions;
  animals = (await getJSON("/getAgents")).positions;
  stats = await getJSON("/getStats");
  draw();
  setTimeout(update, STEP_TIME);
}

async function start() {
  gl=glCanvas.getContext("webgl2",{alpha:false});
  if(!gl) { info.textContent="WebGL2 is not supported by this browser."; return; }

  program=makeProgram(colorVertex,colorFragment);
  quad=makeQuad();

  const response=await fetch("/init", {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
  const data=await response.json();
  width=data.width; height=data.height;

  paths=(await getJSON("/getPaths")).positions;
  cages=(await getJSON("/getObstacles")).positions;
  entrances=(await getJSON("/getEntrances")).positions;
  stats=await getJSON("/getStats");

  resize();
  addEventListener("resize",()=>{ resize(); draw(); });
  update();
}

start().catch(err=>{ console.error(err); info.textContent="Error: "+err.message; });
