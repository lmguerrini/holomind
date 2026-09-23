/** What a WebGL2 context was asked, in the order it was asked it, and whether a frame it drew ended in a
 *  completion barrier (audit port P-5).
 *
 *  A WebGL command is asynchronous: a context that is only ever asked to `drawArrays` has, when the
 *  function that issued those draws returns, told the driver what to paint and nothing about when the
 *  painting will be readable. A caller that reads the frame straight after such a draw reads whatever has
 *  composited by then, which is why the completion barrier exists -- `readPixels` (which the spec makes
 *  wait for the writes it reads to land) followed by `finish` (which waits for the rest) -- as the *last*
 *  thing a draw asks its context for. Nothing in Node runs a GPU, so the barrier cannot be observed as a
 *  pixel here; it can only be observed as a fact about the order of the context's own call log, which is
 *  what this module records and judges.
 *
 *  The double is the same shape as the one `test/renderer3d.test.mjs` builds for itself -- the same
 *  constants, the same no-op methods -- with one difference: it writes every call into one ordered list,
 *  so a check can ask not merely *whether* a barrier was requested but whether it was requested *last*,
 *  after the frame's last draw, which is the property the port pins.
 *
 *  Node-like:
 *
 *    import { createRecordingContext, completionBarrierOf } from "./support/gl-completion-barrier.mjs";
 *    const context = createRecordingContext();
 *    createRenderer3D({ getContext: (kind) => (kind === "webgl2" ? context.gl : null) }).draw(scene, view);
 *    assert.equal(completionBarrierOf(context.calls).complete, true, completionBarrierOf(context.calls).detail);
 */

/** The two calls a completion barrier is made of, in the order they have to come. `readPixels` alone
 *  drains the pixels a caller asked for and nothing else; `finish` is the one that blocks on everything
 *  still in flight, so the pair -- in this order, after the last draw -- is the barrier. */
export const BARRIER_CALLS = Object.freeze(["readPixels", "finish"]);

/** The calls that put geometry, uniforms or state on the context: the work a frame is made of, and the
 *  work a barrier has to sit after. */
export const DRAW_CALLS = Object.freeze(["drawArrays"]);

/** The constants `createRenderer3D` reads off its context, with the numeric values the WebGL2
 *  specification fixes for them -- the same values the other WebGL2 double in this suite carries. */
const CONSTANTS = Object.freeze({
  COLOR_BUFFER_BIT: 16384,
  LINES: 1,
  POINTS: 0,
  ARRAY_BUFFER: 34962,
  STATIC_DRAW: 35044,
  FLOAT: 5126,
  VERTEX_SHADER: 35633,
  FRAGMENT_SHADER: 35632,
  COMPILE_STATUS: 35713,
  LINK_STATUS: 35714,
  BLEND: 3042,
  SRC_ALPHA: 770,
  ONE_MINUS_SRC_ALPHA: 771,
});

/** The methods the double answers with a value, and the value each one answers with. Everything else the
 *  renderer asks for is recorded and answers `undefined`. */
const ANSWERING = Object.freeze({
  createShader: () => ({}),
  getShaderParameter: () => true,
  getShaderInfoLog: () => "",
  createProgram: () => ({}),
  getProgramParameter: () => true,
  getProgramInfoLog: () => "",
  getAttribLocation: () => 0,
  getUniformLocation: () => ({}),
  createVertexArray: () => ({}),
  createBuffer: () => ({}),
});

/** The methods whose only job here is to be asked: each is recorded, in call order, and does nothing. */
const NOOP_METHODS = Object.freeze([
  "shaderSource",
  "compileShader",
  "deleteShader",
  "attachShader",
  "linkProgram",
  "deleteProgram",
  "bindVertexArray",
  "deleteVertexArray",
  "bindBuffer",
  "bufferData",
  "deleteBuffer",
  "enableVertexAttribArray",
  "vertexAttribPointer",
  "uniform4fv",
  "lineWidth",
  "viewport",
  "clearColor",
  "clear",
  "useProgram",
  "enable",
  "disable",
  "blendFunc",
  "drawArrays",
  "readPixels",
  "finish",
]);

/** A WebGL2 context double that records every call it is asked, in the order it is asked it, and answers
 *  with the values `createRenderer3D` needs to get through a draw. The log is the thing the barrier check
 *  reads; `draws` and `barriers` are pre-counted conveniences a test may assert on directly. */
export function createRecordingContext() {
  const calls = [];
  const record = (name) =>
    function (...args) {
      calls.push({ name, args });
      return ANSWERING[name] ? ANSWERING[name](...args) : undefined;
    };

  const gl = { ...CONSTANTS };
  for (const [name, answer] of Object.entries(ANSWERING)) {
    gl[name] = record(name);
  }
  for (const name of NOOP_METHODS) {
    gl[name] = record(name);
  }
  return { gl, calls };
}

/** Whether the call log ends in the barrier: a `readPixels` whose next -- and last -- call is `finish`,
 *  with no draw asked for in between or after. */
function endsInBarrier(names) {
  const last = names.length - 1;
  return names[last] === BARRIER_CALLS[1] && names[last - 1] === BARRIER_CALLS[0];
}

/** Judges an ordered call log against the property the port pins: every frame the context was asked to
 *  draw was followed by a completion barrier before anything else was asked of it, and the last thing the
 *  context was asked for is that barrier. `complete` is the whole property; the other fields are the
 *  halves a failing check names in its own sentence.
 *
 *  A log with no draw in it is never `complete`: a renderer that draws nothing cannot have completed a
 *  frame, and a check that accepted an empty log would accept a renderer that never drew at all. */
export function completionBarrierOf(calls) {
  const names = calls.map((call) => call.name);
  const draws = names.filter((name) => DRAW_CALLS.includes(name)).length;

  // A barrier is a `readPixels` whose immediate successor is `finish`; the pair is counted once, at the
  // `readPixels`, so a log that asks for one without the other is not a barrier at all.
  let barriers = 0;
  for (let index = 0; index < names.length - 1; index += 1) {
    if (names[index] === BARRIER_CALLS[0] && names[index + 1] === BARRIER_CALLS[1]) barriers += 1;
  }

  // The last draw the log carries, and whether a barrier sits between it and the end of the log -- the
  // part of the property that says a caller returning from `draw()` cannot read a half-composited frame.
  const lastDraw = names.map((name, index) => [name, index]).filter(([name]) => DRAW_CALLS.includes(name)).pop();
  const lastDrawIndex = lastDraw ? lastDraw[1] : -1;
  const barrierAfterLastDraw = endsInBarrier(names.slice(lastDrawIndex + 1));

  const complete = draws > 0 && barriers > 0 && barrierAfterLastDraw;
  const detail =
    draws === 0
      ? "the context was asked to draw nothing, so there is no frame whose completion could have been waited for"
      : `draw() issued ${barriers} frame-completion barrier(s) after ${draws} draw call(s), and the last thing the context was asked for was ${names[names.length - 1]}`;
  return { calls: names, draws, barriers, barrierAfterLastDraw, complete, detail };
}
