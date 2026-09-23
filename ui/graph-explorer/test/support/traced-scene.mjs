/** A runtime read trace over a derived scene (audit port P-1).
 *
 *  A-09 asserts a *shape*: it walks the derived scene and fails if an epistemic field is sitting in it.
 *  That assertion cannot see a read. A renderer handed the scene could read a field nobody listed -- read
 *  it, get `undefined` back, and carry on -- and A-09 would still pass, because the field it read was
 *  never in the scene to be found. This module supplies the other half, the one a Proxy can do and a
 *  shape walk cannot: it wraps the derived scene so that *every property read is recorded*, and it
 *  checks each read against a field allowance -- the exact set of names a renderer of this project is
 *  allowed to ask a scene for. A read of anything outside the allowance, present or absent, is a
 *  violation; so is any write, deletion or redefinition, since a renderer draws a scene and never edits
 *  one. Nothing about the scene itself changes: the wrapper hands back the same values, in the same
 *  shape, and the trace lives entirely in this test support module.
 *
 *  The allowance is stated here, in the test tree, rather than read out of `src/`, so that it can be
 *  tighter than the code: it is the field list ADR-009 gives ("only ids, labels, kinds, positions,
 *  cluster and lens membership, and emphasis in [0, 1]") plus the scene-level frame those sit in. A
 *  field the scene legitimately carries but a renderer has no business reading -- `layoutSeed`, say --
 *  is therefore in the allowance only because the renderers genuinely read it; adding a name here is a
 *  decision this file records, not one the code makes silently.
 *
 *  Node-like:
 *
 *    import { traceSceneReads } from "./support/traced-scene.mjs";
 *    const trace = traceSceneReads(deriveScene(document));
 *    someRenderer.draw(trace.scene, view);
 *    assert.deepEqual(trace.violations, []);
 */

/** The scene-level frame: what the derivation itself put beside the nodes. */
const SCENE_FIELDS = Object.freeze([
  "snapshotId",
  "schemaVersion",
  "layoutSeed",
  "cameraPresets",
  "nodes",
  "edges",
  "clusters",
  "lensStates",
  "paths",
  "reducedMotionPath",
  "textEquivalent",
  "omittedEvidenceCount",
]);

/** What a renderer may read off one node, off one relation, and off the containers beside them. */
const NODE_FIELDS = Object.freeze(["id", "label", "kind", "position", "clusters", "lensMembership", "emphasisByLens"]);
const EDGE_FIELDS = Object.freeze(["id", "family", "source", "target", "controlPoint"]);
const LENS_FIELDS = Object.freeze(["lensId", "version", "activationReason", "membership", "emphasis"]);
const PATH_FIELDS = Object.freeze(["id", "title", "orderedNodeIds", "relations", "citations", "narration", "provenance"]);
const PRESET_FIELDS = Object.freeze(["id", "label", "position", "target"]);
const CLUSTER_ROOT_FIELDS = Object.freeze(["contexts", "bridges", "expansions", "all"]);
const CLUSTER_FIELDS = Object.freeze(["id", "label", "nodeIds"]);
const EXPANSION_FIELDS = Object.freeze(["layer", "clusterId", "label", "nodeIds", "truncated"]);

/** Array methods and the other non-data keys a reader touches on the way to the data. A read whose
 *  value is a function is recorded but never flagged: `node.constructor` is a fact about the language,
 *  not a field the scene carries. */
const NON_DATA_KEYS = Object.freeze(["length", "then"]);

const FIELDS_BY_ROLE = new Map([
  ["scene", SCENE_FIELDS],
  ["node", NODE_FIELDS],
  ["edge", EDGE_FIELDS],
  ["lens", LENS_FIELDS],
  ["path", PATH_FIELDS],
  ["preset", PRESET_FIELDS],
  ["clusterRoot", CLUSTER_ROOT_FIELDS],
  ["cluster", CLUSTER_FIELDS],
  ["expansionBucket", EXPANSION_FIELDS],
]);

/** The role of what a read of `key` off a `role`-shaped object returns. `dynamic` is the role for the
 *  containers keyed by data rather than by field name -- a node's `emphasisByLens` is keyed by lens id,
 *  a lens's `emphasis` likewise -- so any key read there is a key the *document* chose, and only the
 *  read itself is recorded. */
function roleForChild(role, key) {
  if (role === "scene") {
    if (key === "nodes") return "nodeList";
    if (key === "edges") return "edgeList";
    if (key === "clusters") return "clusterRoot";
    if (key === "lensStates") return "lensList";
    if (key === "paths") return "pathList";
    if (key === "cameraPresets") return "presetList";
    return "dynamic";
  }
  if (role === "clusterRoot") return key === "expansions" ? "expansionBuckets" : "clusterList";
  return "dynamic"; // inside a node, edge, lens, path, preset, cluster or expansion bucket
}

const LIST_ELEMENT_ROLE = new Map([
  ["nodeList", "node"],
  ["edgeList", "edge"],
  ["lensList", "lens"],
  ["pathList", "path"],
  ["presetList", "preset"],
  ["clusterList", "cluster"],
  ["expansionBucketList", "expansionBucket"],
]);

function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value) && !(value instanceof Map);
}

function describeRead(path, key) {
  return /^\d+$/.test(key) ? `${path}[${key}]` : `${path}.${String(key)}`;
}

/** Wraps `scene` so every read is recorded and every read outside the allowance is a violation. The
 *  returned object carries the wrapped scene beside the three lists a check asserts on. */
export function traceSceneReads(scene, { label = "renderer" } = {}) {
  const reads = [];
  const writes = [];
  const violations = [];

  function record(kind, path, key, detail) {
    const entry = detail === undefined ? { path, key, by: label } : { path, key, by: label, detail };
    if (kind === "write") writes.push(entry);
    else reads.push(entry);
    return entry;
  }

  /** Records an edit for what it is: the trace is about reading, so an edit is always recorded with its
   *  own sentence and always flagged, whatever field it touched. */
  function recordEdit(path, key) {
    record("write", path, key, `${describeRead(path, key)} was edited; a ${label} draws a scene and never edits one`);
    flag(path, key, "was edited; a renderer draws a scene and never edits one");
  }

  function flag(path, key, reason) {
    violations.push({ path, key, by: label, detail: `${describeRead(path, key)} ${reason}` });
  }

  function wrap(value, path, role) {
    if (Array.isArray(value)) {
      const elementRole = LIST_ELEMENT_ROLE.get(role);
      return new Proxy(value, {
        get(target, key, receiver) {
          if (typeof key === "symbol") return Reflect.get(target, key, receiver);
          record("read", path, key);
          const held = Reflect.get(target, key, receiver);
          if (!(key in target) && key !== "length") {
            flag(path, key, "was read although the scene does not carry it");
            return held;
          }
          if (typeof held === "function") return held; // an array's own methods: recorded, never flagged
          if (/^\d+$/.test(key)) return elementRole === undefined ? held : wrap(held, `${path}[${key}]`, elementRole);
          return held;
        },
        has(target, key) {
          record("read", path, key);
          return Reflect.has(target, key);
        },
        set(target, key, value) {
          recordEdit(path, key);
          return Reflect.set(target, key, value);
        },
        deleteProperty(target, key) {
          recordEdit(path, key);
          return Reflect.deleteProperty(target, key);
        },
      });
    }

    if (value instanceof Map) {
      // A Map's methods read internal slots, so they are handed back bound: the reads they make are
      // recorded here, and the values they answer are wrapped like any other.
      const mapGet = Map.prototype.get;
      const mapHas = Map.prototype.has;
      return new Proxy(value, {
        get(target, key, receiver) {
          if (typeof key === "symbol") return Reflect.get(target, key, receiver);
          record("read", path, key);
          if (key === "get") return (candidate) => {
            const held = mapGet.call(target, candidate);
            return held === undefined ? undefined : wrap(held, `${path}.get(${JSON.stringify(candidate)})`, roleForChild(role, key));
          };
          if (key === "has") return (candidate) => mapHas.call(target, candidate);
          if (key === "size") return mapGet.call(target, "size") ?? Reflect.get(target, key, receiver);
          const held = Reflect.get(target, key, receiver);
          return typeof held === "function" ? held.bind(target) : held;
        },
        set(target, key, value) {
          recordEdit(path, key);
          return Reflect.set(target, key, value);
        },
        deleteProperty(target, key) {
          recordEdit(path, key);
          return Reflect.deleteProperty(target, key);
        },
      });
    }

    if (!isPlainObject(value)) return value; // a primitive: nothing to trace and nothing to read

    const fields = FIELDS_BY_ROLE.get(role);
    return new Proxy(value, {
      get(target, key, receiver) {
        if (typeof key === "symbol") return Reflect.get(target, key, receiver);
        record("read", path, key);
        const held = Reflect.get(target, key, receiver);
        if (typeof held === "function" || NON_DATA_KEYS.includes(key)) return held;
        if (fields !== undefined && !fields.includes(key)) {
          flag(path, key, `is not one of the fields a ${label} may read off ${role} (${fields.join(", ")})`);
          return held;
        }
        return wrap(held, `${path}.${key}`, roleForChild(role, key));
      },
      has(target, key) {
        record("read", path, key);
        return Reflect.has(target, key);
      },
      set(target, key, value) {
        recordEdit(path, key);
        return Reflect.set(target, key, value);
      },
      deleteProperty(target, key) {
        recordEdit(path, key);
        return Reflect.deleteProperty(target, key);
      },
    });
  }

  return { scene: wrap(scene, "scene", "scene"), reads, writes, violations };
}

/** The distinct property paths that were read, in first-read order: the read surface one renderer
 *  actually used, as a sentence list a check can put in its own detail. */
export function readSurface(trace) {
  const seen = new Set();
  const surface = [];
  for (const read of trace.reads) {
    const at = describeRead(read.path, read.key);
    if (seen.has(at)) continue;
    seen.add(at);
    surface.push(at);
  }
  return surface;
}
