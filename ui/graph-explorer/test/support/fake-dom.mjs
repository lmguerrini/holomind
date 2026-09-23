/** A hand-built, dependency-free DOM double for testing `mount` under Node, with no browser and no
 *  jsdom-shaped package: just the handful of methods `mount.mjs` and the two renderers actually call.
 *  The fake canvas contexts record nothing and compute nothing -- they exist only so `draw()` can
 *  complete without a real GPU or a real 2D canvas, so this suite exercises the true wiring (elements
 *  created, listeners attached, `unmount` tearing them down) without pretending to check pixels a fake
 *  context never really painted. Pixel-level checks belong to the reference rasteriser instead.
 *
 *  It carries just enough layout for the parts of `mount` that need some: `clientWidth`/`clientHeight`
 *  (0 until a test gives them a number, exactly like an element with no layout -- or read through the
 *  `hostBox` function `createFakeContainer` below can be given, which stands in for the host's own
 *  stylesheet by answering, per element, the box that stylesheet would lay it out in -- and an inline
 *  `style.width`/`style.height` wins over both, the way it does in a browser, so an element that
 *  inline-sizes itself measures its own latched value), a `style` box, and
 *  a `getBoundingClientRect()` derived from whatever CSS size was set -- so a synthetic pointer event can
 *  be placed at a node's own projected position and the canvas's own coordinate conversion is exercised
 *  for real, and the DOM's own `replaceChild`, which `mount` uses to put a frame where its canvas stood.
 *  A window also carries a `ResizeObserver` here, because one carries it in a browser and `mount` reaches
 *  for it; it is extended by hand rather than the code weakened to go without. `textContent` reads back as every descendant's text concatenated, and writing it clears the
 *  children, so an element built with `createElement`/`textContent` reads like the text it holds. */

function noop() {}

function createFakeStyle() {
  return { width: "", height: "", display: "", position: "" };
}

function createFake2DContext() {
  return {
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 1,
    font: "",
    textAlign: "start",
    textBaseline: "alphabetic",
    /** Every `fillText` this context was asked to paint, in call order: the text and where it went. */
    textRuns: [],
    /** Every `arc` and every `stroke` this context was asked for, in call order, with the style each one
     *  carried -- enough for a check to see that a draw happened, and what a draw singled out. */
    arcs: [],
    strokes: [],
    fillRect: noop,
    clearRect: noop,
    beginPath: noop,
    moveTo: noop,
    lineTo: noop,
    stroke() {
      this.strokes.push({ strokeStyle: this.strokeStyle, lineWidth: this.lineWidth });
    },
    arc(x, y, radius) {
      this.arcs.push({ x, y, radius });
    },
    fill: noop,
    save: noop,
    restore: noop,
    fillText(text, x, y) {
      this.textRuns.push({ text, x, y });
    },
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
    BLEND: enumName("BLEND"),
    SRC_ALPHA: enumName("SRC_ALPHA"),
    ONE_MINUS_SRC_ALPHA: enumName("ONE_MINUS_SRC_ALPHA"),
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
    enable: noop,
    disable: noop,
    blendFunc: noop,
    lineWidth: noop,
  };
}

function createFakeElement(doc, tag, hostBox = null) {
  const listeners = new Map();
  let ownText = "";
  let assignedWidth = 0;
  let assignedHeight = 0;
  const element = {
    tagName: tag,
    ownerDocument: doc,
    children: [],
    className: "",
    width: 0,
    height: 0,
    style: createFakeStyle(),
    attributes: {},
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    removeChild(child) {
      this.children = this.children.filter((candidate) => candidate !== child);
      return child;
    },
    /** The DOM's own replace, with the DOM's own effect: the new child takes the old one's place and the
     *  old one is detached, which is what lets `mount` swap a bare canvas for the frame around it without
     *  ever holding the same element in two parents. */
    replaceChild(newChild, oldChild) {
      const index = this.children.indexOf(oldChild);
      if (index === -1) throw new Error("replaceChild: the element to replace is not a child of this element");
      this.children[index] = newChild;
      return oldChild;
    },
    setAttribute(name, value) {
      this.attributes[name] = value;
    },
    getAttribute(name) {
      return this.attributes[name] ?? null;
    },
    /** The element's own CSS box, as a browser would report it: whatever `style` was set to, falling
     *  back to the backing store when nothing was. The origin is the document's own. */
    getBoundingClientRect() {
      const measure = (value, fallback) => {
        const parsed = Number.parseFloat(value);
        return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
      };
      const width = measure(this.style.width, this.width);
      const height = measure(this.style.height, this.height);
      return { left: 0, top: 0, right: width, bottom: height, width, height };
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
    listenerCount(type) {
      return (listeners.get(type) ?? []).length;
    },
    dispatch(type, event) {
      for (const handler of listeners.get(type) ?? []) handler(event);
    },
  };
  Object.defineProperty(element, "textContent", {
    enumerable: true,
    get() {
      if (element.children.length === 0) return ownText;
      return element.children.map((child) => child.textContent).join("");
    },
    set(value) {
      ownText = value === null || value === undefined ? "" : String(value);
      element.children = [];
    },
  });
  // The element's own reported box, with a browser's own precedence: an inline `style.width`/`style.height`
  // wins over the host's stylesheet, so an element that inline-sizes itself measures its own latched value
  // on every later read -- exactly as a real element does, and exactly what the stylesheet-only model below
  // used to hide. Only a plain pixel length counts as an inline size here; a percentage or any other unit is
  // left to the host's own model, the only thing here that could resolve it. Below that precedence, reading
  // still never computes anything: the host's own stylesheet, modelled by the test, answers, and whatever a
  // test assigned answers when no model was given -- 0 until then, exactly like an element with no layout.
  for (const axis of ["width", "height"]) {
    const assigned = () => (axis === "width" ? assignedWidth : assignedHeight);
    const inlinePx = () => {
      const parsed = /^(\d+(?:\.\d+)?)px$/.exec(element.style[axis] ?? "");
      const value = parsed ? Number(parsed[1]) : NaN;
      return Number.isFinite(value) && value > 0 ? value : null;
    };
    Object.defineProperty(element, axis === "width" ? "clientWidth" : "clientHeight", {
      enumerable: true,
      get() {
        const inline = inlinePx();
        if (inline !== null) return inline;
        const box = typeof hostBox === "function" ? hostBox(element) : null;
        const value = box && Number.isFinite(box[axis]) ? box[axis] : assigned();
        return value > 0 ? value : 0;
      },
      set(value) {
        if (axis === "width") assignedWidth = value;
        else assignedHeight = value;
        // The host's own act -- a stylesheet change, a container shown or widened -- and therefore the
        // moment the observers of this element are told, exactly as a browser would tell them.
        if (typeof doc.reportBoxChange === "function") doc.reportBoxChange(element);
      },
    });
  }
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

/** One fake `document` plus one root container already attached to it, ready to hand to `mount`. The
 *  document's own `defaultView` is a listener target too, so a test can dispatch `resize` at it -- and it
 *  carries a hand-built `ResizeObserver`, because a browser's window does and `mount` now reaches for it.
 *  `options.hostBox`, when supplied, is the host's own layout as a function of the element being asked:
 *  it stands in for the stylesheet a real host lays the explorer out with, answering for each element the
 *  box that stylesheet would give it (and `null` for every element it does not size, which then reports
 *  whatever a test assigned). */
export function createFakeContainer(options = {}) {
  const hostBox = typeof options.hostBox === "function" ? options.hostBox : null;
  const observers = new Set();
  const boxOf = (element) => ({ width: element.clientWidth, height: element.clientHeight });

  /** Tells every observer of `element` that the box it reports is now the one it reports: the double's
   *  stand-in for the browser's own delivery, called when the host changes a box. */
  function reportBoxChange(element) {
    for (const observer of [...observers]) {
      if (!observer.targets.includes(element)) continue;
      observer.callback([{ target: element, contentRect: boxOf(element) }], observer);
    }
  }

  /** The browser's own `ResizeObserver`, as much of it as `mount` uses: `observe`, `unobserve`,
   *  `disconnect`, and one callback per delivery. An element's box changing is the host's act, so this
   *  class never invents one: the delivery comes from the element's own `clientWidth`/`clientHeight`
   *  being assigned (the double's way of saying the host's box changed), or from
   *  `document.flushResizeObservers()` for a box that changed through a test's own `hostBox` model. */
  class FakeResizeObserver {
    constructor(callback) {
      this.callback = callback;
      this.targets = [];
      observers.add(this);
    }
    observe(target) {
      if (!this.targets.includes(target)) this.targets.push(target);
    }
    unobserve(target) {
      this.targets = this.targets.filter((candidate) => candidate !== target);
    }
    disconnect() {
      this.targets = [];
      observers.delete(this);
    }
  }

  const doc = { createElement: (tag) => createFakeElement(doc, tag, hostBox) };
  doc.reportBoxChange = reportBoxChange;
  /** Delivers to every element currently observed, whatever changed its box -- for a `hostBox` model that
   *  now answers differently, with no assignment for the double to notice. */
  doc.flushResizeObservers = () => {
    for (const observer of [...observers]) {
      for (const target of [...observer.targets]) {
        observer.callback([{ target, contentRect: boxOf(target) }], observer);
      }
    }
  };
  doc.defaultView = createFakeElement(doc, "window", hostBox);
  doc.defaultView.ResizeObserver = FakeResizeObserver;
  const container = createFakeElement(doc, "div", hostBox);
  return { document: doc, container };
}
