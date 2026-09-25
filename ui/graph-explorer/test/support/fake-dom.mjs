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
 *  children, so an element built with `createElement`/`textContent` reads like the text it holds.
 *
 *  Two things here exist for the keyboard: `pressKey`, which models the browser's own activation of a
 *  focused control (a keydown, then the click the browser fires for it), and `createFakeContainer`'s
 *  `pointerOnly` option, which attaches every `click` a module asks for as a `pointerdown` instead -- the
 *  pointer-only regression, mountable on demand so a keyboard check can be shown to catch it.
 *
 *  `createFakeContainer` also answers `observerCount()`: how many resize observers are still attached to
 *  anything, which is the double's own account of what an `unmount` did or did not take down. */

function noop() {}

/** The browser's own activation of a focused control, as much of it as a test needs: a `keydown` for
 *  Enter, or for Space, delivered to `element` -- and then, unless a handler called `preventDefault` on
 *  it, the `click` the browser fires for that keypress. The click carries no pointer at all (`pointerType`
 *  empty, `detail` 0), which is what a keyboard activation looks like, so a control wired to `click` is
 *  activated and a control wired to `pointerdown` alone is not. Enter and Space are the two keys a button
 *  responds to; any other key is delivered and produces nothing.
 *
 *  This is the double's stand-in for behaviour the double does not have -- a real browser's own default
 *  action -- and it is deliberately the *only* way a test presses a key at a control: a check that
 *  activates through it is a check that would go red for a control listening for the pointer instead. */
export function pressKey(element, key) {
  const event = {
    key,
    target: element,
    defaultPrevented: false,
    preventDefault() {
      this.defaultPrevented = true;
    },
  };
  element.dispatch("keydown", event);
  if (event.defaultPrevented) return null;
  if (key !== "Enter" && key !== " ") return null;
  const click = { target: element, pointerType: "", detail: 0 };
  element.dispatch("click", click);
  return click;
}

/** An element's inline style: the plain longhands the scaffold writes, plus the custom-property bag a
 *  module writes a *value* back onto the page through (`mount` writes the deck's own row as
 *  `--graph-explorer-deck-row` on the root). The bag is kept the way a browser keeps one -- a name with a
 *  value, readable back under that name and under no other -- so a check can read what the page was told
 *  without a layout engine to resolve it. Nothing else here is derived from it: a custom property is not a
 *  box, and the host's own stylesheet is still what answers every `clientWidth`/`clientHeight` question. */
function createFakeStyle() {
  const properties = new Map();
  return {
    width: "",
    height: "",
    top: "",
    right: "",
    display: "",
    position: "",
    setProperty(name, value) {
      properties.set(String(name), String(value));
    },
    getPropertyValue(name) {
      return properties.get(String(name)) ?? "";
    },
    removeProperty(name) {
      const value = properties.get(String(name)) ?? "";
      properties.delete(String(name));
      return value;
    },
  };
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
    /** Every closed path this context was asked to `fill`, as the points it was built from, the fill style
     *  it carried, and how many `arc`s had been issued when it was filled -- the polygon half of what `arcs`
     *  records for discs, so a check can read a mark's inner mark (a path, never an `arc`) off the same
     *  context that drew the disc, and can tell that the inner mark's own pass came after every disc rather
     *  than between two of them. */
    polygons: [],
    path: [],
    fillRect: noop,
    clearRect: noop,
    beginPath() {
      this.path = [];
    },
    moveTo(x, y) {
      this.path.push([x, y]);
    },
    lineTo(x, y) {
      this.path.push([x, y]);
    },
    stroke() {
      this.strokes.push({ strokeStyle: this.strokeStyle, lineWidth: this.lineWidth });
    },
    arc(x, y, radius) {
      // The fill style the caller had set when it asked for the arc, the way a browser paints it: a
      // check can then read the hue each mark was drawn in, not only that a mark was drawn.
      this.arcs.push({ x, y, radius, fillStyle: this.fillStyle });
    },
    fill() {
      if (this.path.length > 0) this.polygons.push({ points: this.path, fillStyle: this.fillStyle, arcsAtFill: this.arcs.length });
    },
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

function createFakeElement(doc, tag, hostBox = null, wireAs = null) {
  const listeners = new Map();
  /** The event a listener is actually attached for. `wireAs` is the double's only lie about the DOM: with
   *  `pointerOnly` it turns every `click` a module asks for into a `pointerdown`, so a scaffold wired for
   *  the pointer alone can be mounted and pressed at -- the regression a keyboard-only test must catch. It
   *  is `null` (attach exactly what was asked for) unless a test asks for it. */
  const attachAs = (type) => (typeof wireAs === "function" ? wireAs(type) : type);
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
    /** How tall this element's content is, and where in it the element is scrolled to: the two numbers a
     *  scroll marker is painted from. A browser computes both from layout; this double has no layout to
     *  compute them from, so a test states them -- which is the point: a check of what `mount` paints from
     *  an overflow says what the overflow is, rather than hoping a fake layout engine produced one. Both
     *  default to 0, the reading an element with no content and no scroll position gives. */
    scrollHeight: 0,
    scrollTop: 0,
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
      const attached = attachAs(type);
      const handlers = listeners.get(attached) ?? [];
      handlers.push(handler);
      listeners.set(attached, handlers);
    },
    removeEventListener(type, handler) {
      const attached = attachAs(type);
      const handlers = (listeners.get(attached) ?? []).filter((candidate) => candidate !== handler);
      listeners.set(attached, handlers);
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
  // `options.pointerOnly` is the adversarial host: every `click` a module attaches is attached as a
  // `pointerdown` instead, which is exactly the pointer-only wiring a keyboard check exists to catch. A
  // mount into such a host is a mount nothing a keyboard does can operate, and a test that expects the
  // keyboard to work goes red on it -- which is what makes the ordinary-host check below a real one.
  const wireAs = options.pointerOnly === true ? (type) => (type === "click" ? "pointerdown" : type) : null;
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

  const doc = { createElement: (tag) => createFakeElement(doc, tag, hostBox, wireAs) };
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
  /** How many observers are still attached to anything: the double's own account of what a teardown has
   *  left behind. A mount that disconnected its observer takes its entry out of this set, so a check can
   *  read one number after `unmount` rather than infer the removal from the absence of a delivery. */
  const observerCount = () => observers.size;
  return { document: doc, container, observerCount };
}
