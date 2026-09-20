/** A hand-built, dependency-free DOM double for testing `mount` under Node, with no browser and no
 *  jsdom-shaped package: just the handful of methods `mount.mjs` and the two renderers actually call.
 *  The fake canvas contexts record nothing and compute nothing -- they exist only so `draw()` can
 *  complete without a real GPU or a real 2D canvas, so this suite exercises the true wiring (elements
 *  created, listeners attached, `unmount` tearing them down) without pretending to check pixels a fake
 *  context never really painted. Pixel-level checks belong to the reference rasteriser instead. */

function noop() {}

function createFake2DContext() {
  return {
    fillRect: noop,
    clearRect: noop,
    beginPath: noop,
    moveTo: noop,
    lineTo: noop,
    stroke: noop,
    arc: noop,
    fill: noop,
    save: noop,
    restore: noop,
    set fillStyle(_value) {},
    set strokeStyle(_value) {},
  };
}

function createFakeWebGL2Context() {
  let nextEnum = 1;
  const enums = {};
  const enumName = (name) => {
    enums[name] = nextEnum;
    nextEnum += 1;
    return enums[name];
  };
  return {
    COLOR_BUFFER_BIT: enumName("COLOR_BUFFER_BIT"),
    LINES: enumName("LINES"),
    POINTS: enumName("POINTS"),
    ARRAY_BUFFER: enumName("ARRAY_BUFFER"),
    STATIC_DRAW: enumName("STATIC_DRAW"),
    FLOAT: enumName("FLOAT"),
    VERTEX_SHADER: enumName("VERTEX_SHADER"),
    FRAGMENT_SHADER: enumName("FRAGMENT_SHADER"),
    COMPILE_STATUS: enumName("COMPILE_STATUS"),
    LINK_STATUS: enumName("LINK_STATUS"),
    createShader: () => ({}),
    shaderSource: noop,
    compileShader: noop,
    getShaderParameter: () => true,
    getShaderInfoLog: () => "",
    deleteShader: noop,
    createProgram: () => ({}),
    attachShader: noop,
    linkProgram: noop,
    getProgramParameter: () => true,
    getProgramInfoLog: () => "",
    deleteProgram: noop,
    getAttribLocation: () => 0,
    getUniformLocation: () => ({}),
    createVertexArray: () => ({}),
    bindVertexArray: noop,
    deleteVertexArray: noop,
    createBuffer: () => ({}),
    bindBuffer: noop,
    bufferData: noop,
    deleteBuffer: noop,
    enableVertexAttribArray: noop,
    vertexAttribPointer: noop,
    uniform4fv: noop,
    drawArrays: noop,
    viewport: noop,
    clearColor: noop,
    clear: noop,
    useProgram: noop,
  };
}

function createFakeElement(doc, tag) {
  const listeners = new Map();
  const element = {
    tagName: tag,
    ownerDocument: doc,
    children: [],
    className: "",
    textContent: "",
    width: 0,
    height: 0,
    attributes: {},
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    removeChild(child) {
      this.children = this.children.filter((candidate) => candidate !== child);
      return child;
    },
    setAttribute(name, value) {
      this.attributes[name] = value;
    },
    getAttribute(name) {
      return this.attributes[name] ?? null;
    },
    addEventListener(type, handler) {
      const handlers = listeners.get(type) ?? [];
      handlers.push(handler);
      listeners.set(type, handlers);
    },
    removeEventListener(type, handler) {
      const handlers = (listeners.get(type) ?? []).filter((candidate) => candidate !== handler);
      listeners.set(type, handlers);
    },
    dispatch(type, event) {
      for (const handler of listeners.get(type) ?? []) handler(event);
    },
  };
  if (tag === "canvas") {
    let context2D = null;
    let contextWebGL2 = null;
    element.getContext = (kind) => {
      if (kind === "2d") return context2D ?? (context2D = createFake2DContext());
      if (kind === "webgl2") return contextWebGL2 ?? (contextWebGL2 = createFakeWebGL2Context());
      return null;
    };
  }
  return element;
}

/** One fake `document` plus one root container already attached to it, ready to hand to `mount`. */
export function createFakeContainer() {
  const doc = { createElement: (tag) => createFakeElement(doc, tag) };
  const container = createFakeElement(doc, "div");
  return { document: doc, container };
}
