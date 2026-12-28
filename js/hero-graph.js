/*
 * Live hero graph (WebGL 2, no dependency).
 *
 * The static blueprint graph of the hero stays in place as the fallback; this
 * script draws the same graph in 3D on top of it when WebGL 2 is available.
 * Interaction rules and the three-light studio shading are adapted from the
 * "saql" skill (github.com/Pythonation/saql-3d-stores, MIT licence).
 */
(function () {
  "use strict";

  var canvas = document.querySelector(".hero-graph");
  if (!canvas) return;
  var hero = canvas.closest(".hero");
  var wide = window.matchMedia("(min-width: 1100px)");
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

  // Same layout as the static drawing (440 x 380 units), with a depth for each
  // vertex. The canvas is larger than the drawing so a rotated graph fits.
  var VIEW_W = 560, VIEW_H = 440, CX = 320, CY = 220, FOCAL = 1100;
  var NODES = [
    [80, 90, -40, 0], [200, 60, 50, 1], [320, 110, -60, 0], [140, 200, 70, 0],
    [260, 190, 0, 1], [380, 230, 40, 0], [200, 300, -50, 1], [90, 290, 30, 0],
    [330, 310, 80, 0]
  ].map(function (n) {
    return { x: n[0] - 260, y: 190 - n[1], z: n[2], gold: !!n[3] };
  });
  var EDGES = [
    [0, 1], [1, 2], [0, 3], [1, 3], [1, 4, 1], [2, 4], [2, 5], [3, 4], [4, 5],
    [3, 6], [4, 6, 1], [6, 7], [3, 7], [6, 8], [5, 8], [4, 8]
  ];
  NODES.forEach(function (n) {
    n.delay = Math.min(1, Math.hypot(n.x, n.y, n.z) / 230) * 0.55;
  });

  var gl, program, uniforms = {}, quad;
  var live = false, running = false, visible = true, frame = 0;
  var yaw = 0, pitch = 0, spin = 0;          // chosen by the visitor
  var tilt = [0, 0], tiltTarget = [0, 0];    // follows the pointer, eases back
  var light = [0, 0], lightTarget = [0, 0];
  var sway = 0, swayClock = 0, lastInput = -1e9;
  var reveal = 0, revealStart = 0, lastTime = 0;
  var drag = null;

  var VERT = [
    "#version 300 es",
    "precision highp float;",
    "layout(location=0) in vec2 corner;",
    "uniform vec2 uA, uB, uRes; uniform float uHalf; uniform int uType;",
    "out vec2 vP;",
    "void main(){",
    "  float h = uHalf + 1.0; vec2 p;",
    "  if (uType == 1) {",
    "    vec2 d = uB - uA; float len = max(length(d), 1e-4);",
    "    vec2 n = vec2(-d.y, d.x) / len;",
    "    p = mix(uA, uB, corner.x * 0.5 + 0.5) + n * corner.y * h;",
    "    vP = vec2(0.0, corner.y * h);",
    "  } else {",
    "    p = uA + corner * h; vP = vec2(corner.x, -corner.y) * h;",
    "  }",
    "  gl_Position = vec4((p / uRes * 2.0 - 1.0) * vec2(1.0, -1.0), 0.0, 1.0);",
    "}"
  ].join("\n");

  var FRAG = [
    "#version 300 es",
    "precision highp float; precision highp int;",
    "in vec2 vP; out vec4 frag;",
    "uniform int uType; uniform float uHalf, uAlpha, uRough, uMetal;",
    "uniform vec3 uColor; uniform vec2 uLight;",
    "void main(){",
    "  if (uType == 1) {",                      // edge: a soft-edged ribbon
    "    float a = clamp(uHalf + 0.5 - abs(vP.y), 0.0, 1.0) * uAlpha;",
    "    frag = vec4(uColor * a, a); return;",
    "  }",
    "  float d = length(vP);",
    "  if (uType == 2) {",                      // halo: additive glow
    "    float g = pow(clamp(1.0 - d / uHalf, 0.0, 1.0), 2.2) * uAlpha;",
    "    frag = vec4(uColor * g, 0.0); return;",
    "  }",
    "  float a = clamp(uHalf + 0.5 - d, 0.0, 1.0) * uAlpha;",
    "  vec2 q = vP / uHalf; float r2 = min(dot(q, q), 1.0);",
    "  vec3 n = vec3(q, sqrt(1.0 - r2)), v = vec3(0.0, 0.0, 1.0), r = reflect(-v, n);",
    "  vec3 albedo = pow(uColor, vec3(2.2));",
    "  float key = max(0.0, dot(n, normalize(vec3(-0.7 + uLight.x, 1.0 + uLight.y, 0.6))));",
    "  float fill = 0.30 + 0.16 * n.y + 0.16 * n.x;",
    "  float band = pow(max(0.0, dot(r, normalize(vec3(-0.7 + uLight.x, 0.85 + uLight.y, 0.45)))), mix(95.0, 3.0, uRough));",
    "  float rim = pow(max(0.0, dot(r, normalize(vec3(0.86, 0.3, -0.4)))), mix(44.0, 2.0, uRough));",
    "  vec3 f0 = mix(vec3(0.042), albedo, uMetal);",
    "  vec3 F = f0 + (1.0 - f0) * pow(1.0 - clamp(n.z, 0.0, 1.0), 5.0);",
    "  vec3 c = albedo * (1.0 - uMetal) * (fill + 0.85 * key)",
    "         + F * (0.25 + 0.18 * r.y + (5.0 * band + 2.0 * rim) * (1.0 - 0.78 * uRough));",
    "  c = pow(max(c, vec3(0.0)) / (1.0 + 0.32 * max(c, vec3(0.0))), vec3(1.0 / 2.2));",
    "  frag = vec4(c * a, a);",
    "}"
  ].join("\n");

  function compile(type, source) {
    var shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }

  function setup() {
    gl = canvas.getContext("webgl2", { alpha: true, antialias: false, powerPreference: "low-power" });
    if (!gl) return false;
    program = gl.createProgram();
    compile(gl.VERTEX_SHADER, VERT);
    compile(gl.FRAGMENT_SHADER, FRAG);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    "uA uB uRes uHalf uType uAlpha uRough uMetal uColor uLight".split(" ").forEach(function (name) {
      uniforms[name] = gl.getUniformLocation(program, name);
    });
    quad = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    return true;
  }

  function clamp01(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function ease(x) { x = clamp01(x); return 1 - Math.pow(1 - x, 3); }

  function draw() {
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var cw = canvas.clientWidth, ch = canvas.clientHeight;
    if (!cw || !ch) return;
    var w = Math.round(cw * dpr), h = Math.round(ch * dpr);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    var unit = w / VIEW_W;

    var a = yaw + tilt[0] + sway * 0.42 * Math.sin(swayClock * 0.32);
    var b = pitch + tilt[1] + sway * 0.07 * Math.sin(swayClock * 0.21 + 1.3);
    var ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
    var phase = reveal * 1.75;

    var items = [];
    NODES.forEach(function (n) {
      var x = n.x * ca + n.z * sa, z1 = -n.x * sa + n.z * ca;
      var y = n.y * cb - z1 * sb, z = n.y * sb + z1 * cb;
      var k = FOCAL / (FOCAL - z);
      n.sx = (CX + x * k) * unit; n.sy = (CY - y * k) * unit; n.sz = z; n.k = k * unit;
      n.fade = 0.42 + 0.58 * clamp01((z + 190) / 380);
      n.grow = ease((phase - n.delay) / 0.4);
      if (n.grow > 0) items.push({ z: z, node: n });
    });
    EDGES.forEach(function (e) {
      var p = NODES[e[0]], q = NODES[e[1]];
      if (p.delay > q.delay) { var t = p; p = q; q = t; }
      var grow = ease((phase - p.delay - 0.18) / 0.55);
      if (grow > 0) items.push({ z: (p.sz + q.sz) / 2 - 1, from: p, to: q, grow: grow, gold: !!e[2] });
    });
    items.sort(function (m, n) { return m.z - n.z; });

    gl.viewport(0, 0, w, h);
    gl.useProgram(program);
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(uniforms.uRes, w, h);
    gl.uniform2f(uniforms.uLight, light[0], light[1]);

    function quadAt(type, ax, ay, bx, by, half, color, alpha, rough, metal) {
      gl.uniform1i(uniforms.uType, type);
      gl.uniform2f(uniforms.uA, ax, ay);
      gl.uniform2f(uniforms.uB, bx, by);
      gl.uniform1f(uniforms.uHalf, half);
      gl.uniform3f(uniforms.uColor, color[0], color[1], color[2]);
      gl.uniform1f(uniforms.uAlpha, alpha);
      gl.uniform1f(uniforms.uRough, rough || 0);
      gl.uniform1f(uniforms.uMetal, metal || 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    var GOLD = [0.851, 0.729, 0.471], IVORY = [1, 1, 1], PEARL = [0.62, 0.61, 0.58];
    items.forEach(function (item) {
      if (item.node) {
        var n = item.node, radius = (n.gold ? 7.4 : 6.2) * n.k * n.grow;
        if (n.gold) quadAt(2, n.sx, n.sy, 0, 0, radius * 4.2, GOLD, 0.34 * n.fade * n.grow);
        quadAt(0, n.sx, n.sy, 0, 0, radius, n.gold ? GOLD : PEARL, 1, n.gold ? 0.42 : 0.3, n.gold ? 0.55 : 0);
        return;
      }
      var p = item.from, q = item.to, fade = (p.fade + q.fade) / 2;
      var bx = p.sx + (q.sx - p.sx) * item.grow, by = p.sy + (q.sy - p.sy) * item.grow;
      if (item.gold) quadAt(1, p.sx, p.sy, bx, by, 0.95 * dpr, GOLD, fade);
      else quadAt(1, p.sx, p.sy, bx, by, 0.55 * dpr, IVORY, 0.42 * fade);
    });

    canvas.dataset.frames = String(++frame);
    if (!live) { live = true; hero.classList.add("hero--live"); }
  }

  function settle(value, target, rate, dt) { return value + (target - value) * (1 - Math.exp(-rate * dt)); }

  function tick(now) {
    if (!running) return;
    var dt = Math.min(0.05, (now - lastTime) / 1000 || 0);
    lastTime = now;
    if (reveal < 1) reveal = Math.min(1, (now - revealStart) / 1900);   // wall clock: a slow frame rate cannot stall it
    if (!drag) { yaw += spin * dt; spin *= Math.exp(-3.2 * dt); }
    var idle = !drag && now - lastInput > 3200;
    sway = settle(sway, idle ? 1 : 0, idle ? 0.9 : 5, dt);
    swayClock += dt * sway;
    tilt[0] = settle(tilt[0], tiltTarget[0], 5, dt); tilt[1] = settle(tilt[1], tiltTarget[1], 5, dt);
    light[0] = settle(light[0], lightTarget[0], 4, dt); light[1] = settle(light[1], lightTarget[1], 4, dt);
    draw();
    requestAnimationFrame(tick);
  }

  // The loop only runs while the graph is on screen and motion is welcome.
  function refresh() {
    if (!gl) return;
    var should = visible && !document.hidden && wide.matches && !reduced.matches;
    if (should && !running) {
      running = true; lastTime = performance.now();
      if (!revealStart) revealStart = lastTime;
      requestAnimationFrame(tick);
    }
    if (!should) running = false;
    if (reduced.matches && wide.matches) { reveal = 1; sway = 0; tilt = [0, 0]; light = [0, 0]; draw(); }
  }

  function redrawIfStill() { if (!running && gl && wide.matches) draw(); }

  function reset() { yaw = 0; pitch = 0; spin = 0; lastInput = performance.now(); redrawIfStill(); }

  function start() {
    if (gl || !wide.matches) return;
    try { if (!setup()) { gl = null; return; } } catch (error) { console.warn("hero graph:", error); gl = null; return; }

    canvas.addEventListener("pointerdown", function (e) {
      if (e.button) return;
      drag = { id: e.pointerId, x: e.clientX, y: e.clientY, moved: false, t: performance.now() };
    });
    canvas.addEventListener("pointermove", function (e) {
      if (!drag || e.pointerId !== drag.id) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y, now = performance.now();
      if (!drag.moved) {
        if (Math.abs(dx) + Math.abs(dy) < 4) return;       // a click is not a drag
        drag.moved = true; canvas.setPointerCapture(e.pointerId); canvas.classList.add("is-dragging");
      }
      yaw += dx / 190;
      pitch = Math.max(-0.8, Math.min(0.8, pitch + dy / 240));
      spin = (dx / 190) / Math.max(0.008, (now - drag.t) / 1000);
      spin = Math.max(-4, Math.min(4, spin));
      drag.x = e.clientX; drag.y = e.clientY; drag.t = now; lastInput = now;
      redrawIfStill();
    });
    function release(e) {
      if (!drag || e.pointerId !== drag.id) return;
      if (performance.now() - drag.t > 120) spin = 0;
      drag = null; canvas.classList.remove("is-dragging"); lastInput = performance.now();
    }
    canvas.addEventListener("pointerup", release);
    canvas.addEventListener("pointercancel", release);
    canvas.addEventListener("dblclick", reset);
    canvas.addEventListener("keydown", function (e) {
      var step = 0.16;
      if (e.key === "ArrowLeft") yaw -= step;
      else if (e.key === "ArrowRight") yaw += step;
      else if (e.key === "ArrowUp") pitch = Math.max(-0.8, pitch - step / 2);
      else if (e.key === "ArrowDown") pitch = Math.min(0.8, pitch + step / 2);
      else if (e.key === "Home" || e.key === "Escape") { reset(); e.preventDefault(); return; }
      else return;
      e.preventDefault(); spin = 0; lastInput = performance.now(); redrawIfStill();
    });

    // A light tilt and a moving highlight follow the mouse over the hero.
    hero.addEventListener("pointermove", function (e) {
      if (e.pointerType !== "mouse" || reduced.matches) return;
      var box = hero.getBoundingClientRect();
      var nx = (e.clientX - box.left) / box.width * 2 - 1, ny = (e.clientY - box.top) / box.height * 2 - 1;
      tiltTarget = [nx * 0.10, ny * 0.06]; lightTarget = [nx * 0.45, -ny * 0.30];
    });
    hero.addEventListener("pointerleave", function () { tiltTarget = [0, 0]; lightTarget = [0, 0]; });

    canvas.addEventListener("webglcontextlost", function (e) {
      e.preventDefault(); running = false; gl = null; live = false; hero.classList.remove("hero--live");
    });
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) { visible = entries[0].isIntersecting; refresh(); }).observe(canvas);
    }
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("resize", redrawIfStill);
    reduced.addEventListener("change", refresh);
    refresh();
  }

  wide.addEventListener("change", function () { start(); refresh(); });
  start();
})();
