/** The one projection math shared by every renderer of the scene model -- the Canvas2D renderer, the
 *  WebGL2 renderer and the pure-JS reference rasteriser alike draw from these same functions, so "the
 *  same projection math as the renderers" (the reference rasteriser's own charter) is a fact about the
 *  code, not a promise about it. Nothing here reads an epistemic field: every function takes bare
 *  positions and a view, and returns screen-space geometry only. */

const DEFAULT_VIEWPORT = Object.freeze({ width: 640, height: 480, padding: 48 });
const PERSPECTIVE_FOV_RADIANS = Math.PI / 3; // 60 degrees, fixed so a render is a pure function of the scene and the view alone.
const WORLD_UP = Object.freeze([0, 1, 0]);

function subtract(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
}

function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

function length(a) {
  return Math.sqrt(dot(a, a));
}

function normalize(a) {
  const len = length(a);
  if (len === 0) return [0, 0, 0];
  return [a[0] / len, a[1] / len, a[2] / len];
}

/** An orthonormal camera basis (right, up, forward) looking from `position` at `target`. Falls back to
 *  a fixed right axis when the forward direction is parallel to the world up vector, so the basis is
 *  always well defined for any two distinct points. */
function cameraBasis(position, target) {
  const forward = normalize(subtract(target, position));
  let right = normalize(cross(forward, WORLD_UP));
  if (length(right) === 0) right = [1, 0, 0];
  const up = normalize(cross(right, forward));
  return { right, up, forward };
}

function viewportOf(view) {
  return { ...DEFAULT_VIEWPORT, ...(view.viewport ?? {}) };
}

/** The bounding box of a set of 2D points, expanded by at least one unit on every axis so a single
 *  point (or a set of collinear points) never divides by zero. */
function bounds2D(points) {
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  return { minX, maxX: Math.max(maxX, minX + 1), minY, maxY: Math.max(maxY, minY + 1) };
}

function fitToViewport(point, bounds, viewport) {
  const usableWidth = viewport.width - 2 * viewport.padding;
  const usableHeight = viewport.height - 2 * viewport.padding;
  const spanX = bounds.maxX - bounds.minX;
  const spanY = bounds.maxY - bounds.minY;
  const x = viewport.padding + ((point[0] - bounds.minX) / spanX) * usableWidth;
  const y = viewport.padding + (1 - (point[1] - bounds.minY) / spanY) * usableHeight;
  return [x, y];
}

/** The top-down 2D projection: world x/y only, fit to the viewport by the scene's own bounding box.
 *  World z never enters a 2D render -- the same node cloud viewed in 2D never depends on which way the
 *  z axis happens to point. */
function projectOrthographicTopDown(positions, viewport) {
  const points = [...positions.values()];
  const bounds = bounds2D(points.map(([x, y]) => [x, y]));
  const screen = new Map();
  for (const [id, position] of positions) {
    screen.set(id, fitToViewport([position[0], position[1]], bounds, viewport));
  }
  return screen;
}

function resolveCameraPreset(scene, view) {
  const presets = scene.cameraPresets ?? [];
  if (presets.length === 0) throw new Error("a 3D render requires at least one camera preset; none is recorded");
  if (view.cameraPresetId === undefined) return presets[0];
  const preset = presets.find((candidate) => candidate.id === view.cameraPresetId);
  if (!preset) throw new Error(`camera preset ${JSON.stringify(view.cameraPresetId)} is not one of this scene's own presets`);
  return preset;
}

/** Every node's position folded into the chosen camera's own space: `[right, up, forward]` distance
 *  from the camera, in world units. A node behind the camera (`forward <= 0`) is recorded as such so a
 *  projection can leave it undrawn rather than folding it onto the wrong side of the screen. */
function cameraSpacePositions(positions, cameraPreset) {
  const basis = cameraBasis(cameraPreset.position, cameraPreset.target);
  const camera = new Map();
  for (const [id, position] of positions) {
    const relative = subtract(position, cameraPreset.position);
    camera.set(id, [dot(relative, basis.right), dot(relative, basis.up), dot(relative, basis.forward)]);
  }
  return camera;
}

function projectPerspective(positions, cameraPreset, viewport) {
  const camera = cameraSpacePositions(positions, cameraPreset);
  const aspect = viewport.width / viewport.height;
  const tanHalfFov = Math.tan(PERSPECTIVE_FOV_RADIANS / 2);
  const screen = new Map();
  for (const [id, [camX, camY, camZ]] of camera) {
    if (camZ <= 0) continue; // behind the camera: never drawn, never pickable.
    const ndcX = camX / camZ / (tanHalfFov * aspect);
    const ndcY = camY / camZ / tanHalfFov;
    screen.set(id, [((ndcX + 1) / 2) * viewport.width, ((1 - ndcY) / 2) * viewport.height]);
  }
  return screen;
}

function projectOrthographicCamera(positions, cameraPreset, viewport) {
  const camera = cameraSpacePositions(positions, cameraPreset);
  const points = [...camera.values()].map(([x, y]) => [x, y]);
  const bounds = bounds2D(points);
  const screen = new Map();
  for (const [id, [camX, camY]] of camera) {
    screen.set(id, fitToViewport([camX, camY], bounds, viewport));
  }
  return screen;
}

/** Projects every scene node's world position to screen space for the given `view`, sharing this one
 *  code path between the reference rasteriser and the two renderers.
 *
 *  `view.mode` is `"2d"` (a fixed top-down projection) or `"3d"` (over one of `scene.cameraPresets`,
 *  `view.projection` selecting `"perspective"` (default) or `"orthographic"`). A 3D perspective render
 *  omits a node that falls behind the camera rather than drawing it at a folded, meaningless position;
 *  that omission is a fact about the camera and the node's own recorded position, never about the
 *  renderer inventing or hiding a node of its own accord. */
export function projectSceneToScreen(scene, view = {}) {
  const viewport = viewportOf(view);
  const positions = new Map(scene.nodes.map((node) => [node.id, node.position]));
  const mode = view.mode ?? "2d";
  let screen;
  if (mode === "2d") {
    screen = projectOrthographicTopDown(positions, viewport);
  } else if (mode === "3d") {
    const cameraPreset = resolveCameraPreset(scene, view);
    const projection = view.projection ?? "perspective";
    if (projection === "perspective") {
      screen = projectPerspective(positions, cameraPreset, viewport);
    } else if (projection === "orthographic") {
      screen = projectOrthographicCamera(positions, cameraPreset, viewport);
    } else {
      throw new Error(`unknown 3D projection kind ${JSON.stringify(projection)}`);
    }
  } else {
    throw new Error(`unknown view mode ${JSON.stringify(mode)}`);
  }
  return { viewport, screenPositions: screen };
}

/** A node's own drawn radius in pixels: larger, more emphasised nodes draw (and therefore pick) a
 *  larger disc, monotonically in the emphasis value (A-09's own requirement that emphasis drives size
 *  monotonically). `emphasis` of `undefined` (a lens that never mentions this node) draws at the base
 *  radius. */
export function nodeRadiusPx(emphasis) {
  const BASE_RADIUS = 6;
  const EMPHASIS_RADIUS_GAIN = 6;
  const value = emphasis ?? 0;
  return BASE_RADIUS + EMPHASIS_RADIUS_GAIN * value;
}
