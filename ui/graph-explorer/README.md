# graph-explorer

The first consumer of the public-safe `GraphSnapshotV1`. It is built separately from the Python package
and imports only the snapshot document itself: a `GraphDataSource` (`StaticGraphDataSource`, over a
document, a file or a same-origin URL) feeds an `Engine` that derives one renderer-neutral scene model
from the document's `semantic`, `presentation`, `lens_states` and `paths`; a Canvas2D renderer and a
WebGL2 renderer draw that same scene over the same node identities, and a pure-JS reference rasteriser
draws it again, in Node, for the acceptance suite and the bundle's own untracked PNG stills (the tracked
stills beside the golden snapshot are a deterministic SVG rendering of that same scene). `mount(container, options)`
is host-agnostic: it never assumes `container` has layout, and it returns `{ unmount, select,
selectRelation, expand, replay, compare }` over a provenance drawer (for a node or a relation), lens
comparison, path replay labelled CURATED/DERIVED,
step-by-step neighbourhood expansion from the file alone, an explicit "not in this dataset" notice, and a
reduced-motion path -- never a live query, never an invented node, never a re-computed layout.

The engine never lays out: every position comes from `presentation.node_positions`, produced once by the
projector. The scene model never carries an epistemic field (no `claim_type`, `grounding_mode`,
`rights_class` or `epistemic_axes`) -- only ids, labels, kinds, positions, cluster and lens membership,
and per-lens emphasis in `[0, 1]`.

## Layout

- `src/data-source.mjs` -- `GraphDataSource`, `StaticGraphDataSource`.
- `src/engine.mjs` -- `Engine`, `deriveScene`.
- `src/explorer-state.mjs` -- the renderer-agnostic controller `mount` and the acceptance suite both use.
- `src/scene-projection.mjs`, `src/hit-testing.mjs` -- the projection and hit-testing math every renderer shares.
- `src/renderer2d.mjs`, `src/renderer3d.mjs` -- the Canvas2D and WebGL2 renderers (browser-only).
- `src/raster.mjs` -- the pure-JS reference rasteriser the acceptance suite and the bundle's untracked, human-viewable PNG stills use.
- `src/mount.mjs` -- the host-agnostic mount function.
- `src/provenance.mjs` -- resolves a selected node's or relation's own source references.
- `src/vocabularies.mjs` -- the closed vocabularies the engine and the acceptance suite check values against.
- `src/acceptance.mjs` -- the sixteen acceptance checks and `runAcceptanceSuite`.
- `scripts/bundle.mjs` -- builds `dist/` (untracked) and writes the tracked bundle record.
- `scripts/svg.mjs` -- the deterministic SVG rendering the tracked stills are made of, over the same shared projection math.
- `scripts/print-acceptance.mjs` -- prints the sixteen outcomes for the golden snapshot.

## Scripts

- `npm test` -- the platform test runner over `test/`, no network.
- `npm run bundle` -- builds `dist/` (including two human-viewable PNG stills, untracked) and writes the tracked bundle record beside the golden snapshot: `BUNDLE_MANIFEST.json`, `still-2d.svg`, `still-3d.svg` and `text-equivalent.txt` under `golden/snapshot/viewer/`. The tracked stills are SVG -- text, not pixels -- rendered from the same scene and the same projection math as the PNGs in `dist/`.
- `npm run acceptance` -- prints the sixteen outcomes for the golden snapshot.
