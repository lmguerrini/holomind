/** The closed key sets of the pinned `GraphSnapshotV1` schema, as one walkable shape the data source can
 *  apply to a document's own own-keys before any engine sees it -- and nothing more than that. The pinned
 *  schema is the source of this table: every object it closes with `additionalProperties: false` (or, for
 *  the two layers written as `allOf` + `unevaluatedProperties: false`, with `unevaluatedProperties`), it
 *  lists exactly the properties it declares; every object it leaves open -- `presentation.node_positions`
 *  and `lens_states[].emphasis`, whose own keys the schema types but never enumerates -- is left open
 *  here too. `test/closed-key-sets.test.mjs` reads the pinned schema out of `HOLOCONTRACTS_ROOT` and
 *  asserts this table against it key for key, so the two cannot drift apart silently.
 *
 *  Why the whole document and not only the fields a renderer reads: a closed object is closed by the
 *  producer's own contract, and a key outside it is a field no producer declared. A viewer that walked
 *  only the fields it happens to draw would pass such a document through to every other consumer that
 *  trusts it, which is the class of leak this check exists to stop. Why own keys, and not `Object.keys`:
 *  a key defined non-enumerably is invisible to `Object.keys`, to `JSON.stringify` and to a spread, so it
 *  is exactly the key a producer's document cannot carry -- a JSON document has no such thing -- and it
 *  is read by anything that names it directly. Both are refused by name, before the engine is reached.
 *
 *  The shape is a tree: `keys` is an object's closed key set (`undefined` where the schema leaves the
 *  object open), `fields` names the child objects inside it, and `items` shapes every element of an
 *  array. There is no `members` node: every open map in this schema maps an identifier to a scalar or to
 *  an array of scalars, so its values carry no object to walk. */

/** The six independent axes `vocabularies_v1.json#/$defs/epistemic_axes` closes: a node's `epistemic`
 *  block and every assertion carry the same one, both under `additionalProperties: false`. */
const EPISTEMIC_AXIS_KEYS = [
  "historical_evidence",
  "noetic_authority",
  "perennial_resonance",
  "symbolic_resonance",
  "lens_relevance",
  "creative_potential",
];

/** One `SourceReferenceV1`: `source_reference_v1.schema.json`'s `$defs/source_reference_properties` is
 *  the shared property set, and the snapshot schema's own layer over it adds nothing new -- so the union
 *  the `allOf` evaluates, which `unevaluatedProperties: false` then closes, is exactly this list. */
const SOURCE_REFERENCE_KEYS = [
  "id",
  "work",
  "author",
  "edition",
  "manifestation_id",
  "language",
  "locator",
  "rights_class",
  "licence_id",
  "rights_statement",
  "rights_evidence",
  "public_export_allowed",
  "attribution",
  "url",
];

/** One `AssertionV1`, closed by that schema's own `additionalProperties: false` and re-closed by the
 *  snapshot schema's `unevaluatedProperties: false` over the same property set. */
const ASSERTION_KEYS = [
  "id",
  "statement",
  "claim_type",
  "grounding_mode",
  "reading_layer",
  "epistemic_axes",
  "evidence",
  "interpretation_boundary",
  "status",
  "noetic_facet",
  "temporal",
  "recorded_at",
  "supersedes",
];

const EPISTEMIC_AXES_SHAPE = { keys: EPISTEMIC_AXIS_KEYS };

/** The closed key sets, as the tree `findUndeclaredKey` walks. Each entry's `keys` is the object's own
 *  closed key set, in the schema's own declaration order; an entry with no `keys` is an object the schema
 *  leaves open, whose own keys are free and whose values still get walked. */
export const CLOSED_KEY_SETS = {
  keys: ["snapshot_id", "schema_version", "semantic", "presentation", "lens_states", "paths", "provenance", "accessibility"],
  fields: {
    semantic: {
      keys: ["nodes", "relations", "source_references", "assertions"],
      fields: {
        nodes: {
          items: {
            keys: ["id", "kind", "label", "epistemic", "lens_membership", "public_export_allowed"],
            fields: { epistemic: { keys: ["status", "epistemic_axes"], fields: { epistemic_axes: EPISTEMIC_AXES_SHAPE } } },
          },
        },
        relations: {
          items: {
            keys: ["id", "family", "source", "target", "claim_type", "grounding_mode", "n_ary_configuration_ref", "control_point"],
          },
        },
        source_references: {
          items: {
            keys: SOURCE_REFERENCE_KEYS,
            fields: {
              locator: {
                keys: ["kind", "content_digest", "start_byte", "end_byte", "human_anchor", "passage", "quoted_span"],
                fields: { human_anchor: { keys: ["page", "folio", "section", "line"] } },
              },
            },
          },
        },
        assertions: {
          items: {
            keys: ASSERTION_KEYS,
            fields: {
              epistemic_axes: EPISTEMIC_AXES_SHAPE,
              temporal: { keys: ["valid_from", "valid_to", "temporal_answer"] },
            },
          },
        },
      },
    },
    presentation: {
      keys: ["layout_seed", "node_positions", "camera_presets", "visible_clusters"],
      fields: {
        // Open: `propertyNames` types the keys but never enumerates them, and each value is an array of
        // numbers, so this object is walked for undeclared keys alone and not closed.
        node_positions: {},
        camera_presets: { items: { keys: ["id", "position", "target", "label"] } },
        visible_clusters: { items: { keys: ["id", "label", "node_ids"] } },
      },
    },
    lens_states: {
      items: { keys: ["lens_id", "version", "emphasis", "membership", "activation_reason"], fields: { emphasis: {} } },
    },
    paths: {
      items: { keys: ["id", "title", "ordered_node_ids", "relations", "citations", "narration"] },
    },
    provenance: {
      keys: [
        "producer",
        "created_at",
        "public_export_allowed",
        "generator_version",
        "derivation_key",
        "digest",
        "omitted_private_evidence_count",
        "corpus_revision_id",
        "holomind_run_ref",
      ],
    },
    accessibility: { keys: ["text_equivalent", "reduced_motion_path"] },
  },
};

/** The route of every object `CLOSED_KEY_SETS` closes, in walk order -- `""` is the document itself --
 *  so the closed objects this module names are enumerable rather than implied by the tree's shape. This
 *  is what the schema test compares against the pinned schema, and what the README states. */
export function closedObjectRoutes(shape = CLOSED_KEY_SETS, route = "", routes = []) {
  if (shape.keys) routes.push(route);
  for (const [name, child] of Object.entries(shape.fields ?? {})) {
    const childRoute = route === "" ? name : `${route}.${name}`;
    closedObjectRoutes(child, childRoute, routes);
  }
  if (shape.items) closedObjectRoutes(shape.items, `${route}[]`, routes);
  return routes;
}

/** The key set `CLOSED_KEY_SETS` closes at `route`, or `undefined` where it leaves that object open. */
export function closedKeySetAt(route) {
  let shape = CLOSED_KEY_SETS;
  for (const step of route === "" ? [] : route.split(".")) {
    const match = /^(.*)\[\]$/.exec(step);
    if (match) {
      shape = shape.fields?.[match[1]]?.items;
    } else {
      shape = shape.fields?.[step];
    }
    if (!shape) return undefined;
  }
  return shape.keys;
}

function isPlainObject(value) {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return false;
  const prototype = Object.getPrototypeOf(value);
  return prototype === Object.prototype || prototype === null;
}

function isEnumerable(object, key) {
  return Object.prototype.propertyIsEnumerable.call(object, key);
}

function childRoute(route, name) {
  return route === "" ? name : `${route}.${name}`;
}

function walk(value, shape, route) {
  if (Array.isArray(value)) {
    if (!shape.items) return null;
    for (let index = 0; index < value.length; index += 1) {
      const found = walk(value[index], shape.items, `${route}[${index}]`);
      if (found) return found;
    }
    return null;
  }
  // Anything that is not a plain object is the shape checks' own business, not this walk's: a value that
  // is not an object at all has no keys to declare.
  if (!isPlainObject(value)) return null;
  const allowed = shape.keys ? new Set(shape.keys) : null;
  for (const key of Object.getOwnPropertyNames(value)) {
    if (!isEnumerable(value, key)) return { route: route === "" ? "the document" : route, key, enumerable: false };
    if (allowed && !allowed.has(key)) return { route: route === "" ? "the document" : route, key, enumerable: true };
  }
  for (const [name, childShape] of Object.entries(shape.fields ?? {})) {
    if (!Object.prototype.hasOwnProperty.call(value, name)) continue;
    const found = walk(value[name], childShape, childRoute(route, name));
    if (found) return found;
  }
  return null;
}

/** The first own key `document` carries that its own closed key set does not declare, or the first own
 *  key it does not enumerate, as `{ route, key, enumerable }` -- or `null` when it carries none. The walk
 *  is depth-first in the schema's own declaration order, so the refusal a document earns is deterministic
 *  and the same on every run. */
export function findUndeclaredKey(document, shape = CLOSED_KEY_SETS) {
  return walk(document, shape, "");
}
