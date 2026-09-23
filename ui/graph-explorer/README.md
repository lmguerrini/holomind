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
step-by-step neighbourhood expansion from the file alone, an explicit "not in this dataset" notice, a
pointer hit that resolves through the same hit test every renderer uses, and a reduced-motion path --
never a live query, never an invented node, never a re-computed layout.

The engine never lays out: every position comes from `presentation.node_positions`, produced once by the
projector. The scene model never carries an epistemic field (no `claim_type`, `grounding_mode`,
`rights_class` or `epistemic_axes`) -- only ids, labels, kinds, positions, cluster and lens membership,
and per-lens emphasis in `[0, 1]`.

## Marks, emphasis and interaction

Every rendering draws from one mark table, `src/marks.mjs`: `markForNode(node, { activeLensId, selected,
emphasised })` returns a node's own disc (`shape`, `radius`, `hue`, `ring`) and `strokeForRelation` a
relation's stroke. The table carries exactly one hue per member of the closed node-kind vocabulary -- an
unrecognised kind draws the vocabulary's own `UNKNOWN` tint, never a neighbour's -- and the radius is
still the shared base-plus-lens-emphasis rule the two browser renderers always agreed on. The dark field
and the light mark are unchanged: the hues are tints on it, not a palette, and a relation's stroke is
never keyed on its family.

`mount` derives one `emphasis` object on every draw -- `{ selectedId, selectedRelationId, pathNodeIds,
pathRelationIds, expansionNodeIds }`, read from the controller's own state and its last replay and
expansion -- and hands it to every renderer, so `select`, `selectRelation`, `expand` and `replay` are
visible in the frame and not merely in a panel: an emphasised node draws its ring, an emphasised relation
the emphasised stroke. In the 3D view the emphasised stroke is drawn as two width-1 segments offset half a
stroke to either side of the centre line, in the emphasis hue -- a channel chosen over `gl.lineWidth`
because widths above 1 are a no-op on most WebGL2 drivers, so the emphasis had to be carried by geometry
and hue (both already the mark table's own) rather than by a width the driver is free to ignore.
Pointer selection is that same rule from the other side: `mount` listens for
`pointerdown` on the 2D canvas, converts to canvas coordinates, and asks the shared hit test over the same
projection -- a hit selects, a miss does nothing at all.

Each renderer draws `node.label` at the projected position offset by the mark's own radius, in a fixed
system font stack, cut with an ellipsis past a fixed width; a node the scene does not carry gets no label,
and none is derived. The 3D view draws them on a transparent Canvas2D layer over the WebGL canvas,
positioned by the same projection the WebGL pass used.

A document that carries no nodes at all is the one case `mount` answers in words rather than in marks: the
explorer root carries `.graph-explorer-empty-state` with the fixed sentence `this document carries no nodes`,
every renderer draws the bare field, and there is no node to select, expand or replay -- none is invented to
fill the space. A document that carries nodes and no relations is not that case: it is a scene with marks and
no strokes, and it draws as one. `unmount` takes the empty state away with the rest of the scaffold.

A document whose `presentation.camera_presets` is empty is legal -- the pinned schema requires the array
and does not require it to be non-empty -- and it is the second case `mount` answers in words rather than
in marks: the 3D panel carries `.graph-explorer-view-3d-notice` with the fixed sentence `this document
records no camera preset, so the 3D view is not drawn; the 2D view is drawn top-down and needs no camera`,
while the 2D view draws exactly as it does for any other document, the top-down projection reading no
camera at all. The alternative -- a default camera fitted to where the nodes happen to sit -- is a
viewpoint derived from the document's own points rather than a field the document recorded, which is the
re-computed layout this viewer forbids; so no camera is invented, and the panel says why it is empty
rather than being blank. That panel's two canvases are the size of the box they occupy whether or not
anything is painted through them: the 3D canvas and its label layer are given the frame's CSS size and the
matching backing store even on the branch that draws nothing, so no canvas this module builds ever keeps
the 300x150 bitmap a canvas element starts life with inside a larger box.

A *view* can also be empty while the document is not: a document whose recorded positions all sit at a
magnitude where the projection yields no finite screen coordinate, or a camera preset that looks from the
point it looks at, or -- the remaining case -- a camera that is well defined and a document every node of
which falls behind it. Each of those panels carries one fixed sentence naming the cause that actually
holds, in `.graph-explorer-view-2d-notice` for the 2D panel and `.graph-explorer-view-3d-empty-notice` for
the 3D one, inside the panel's own frame; the second and third are told apart by asking the camera first
and the positions second, and a document with no nodes at all keeps the single empty-state sentence above
instead. Nothing is invented to fill the view: no layout is recomputed and no camera is fitted to the
points, and the sentence goes away the moment the view is no longer empty.

`src/explorer.css` lays the two views side by side above the panels, stacked below one fixed narrow width,
and gives the top grid row a definite height (`420px`) so both rows' boxes are measurable. The panels sit
in the grid's *implicit* rows, and those rows are sized `minmax(0, 1fr)`; the root carries the page bound
-- `box-sizing: border-box` and `height: calc(100vh - 16px)`, the user-agent's own 8px body margin top and
bottom. It is worth being exact about which of those does the bounding, because an earlier version of this
paragraph claimed something that is not true of grid layout: a definite container height does not shrink an
`auto` row. An `auto` row takes its content's own height and overflows the container once that content
grows -- the definite height fixes the *container's* box, never the row's ceiling. A `1fr` track does
resolve against the definite height, so each panel row takes an equal share of exactly what the views left
behind; `minmax`'s `0` floor removes the automatic minimum size that would otherwise let a panel's own
content raise its track's floor, and each panel is a scroll container with `min-height: 0` of its own. The
panels' place on the page is therefore a property of the layout rather than of what they happen to carry:
the rows that must keep their size do, the rows that read the scene take their share and scroll, and the
panels of a 1280x800 host stay inside the viewport no matter how many provenance terms a selection puts in
the drawer -- the twenty-two terms a selected node carries included, after a replay and an expansion as
readily as at load. The narrow layout releases the bound (`height: auto`), both stacked views needing their
two definite rows.

On a host that reports a width, `mount` wraps each view in a frame of its own -- the 2D canvas in a frame
by itself, the WebGL canvas and its label layer in the frame they share -- and sizes every canvas from the
box its own frame reports, never from the container, which spans both columns. The frames are the one kind
of element `mount` measures, and nothing ever writes an inline size to one: an inline style wins over the
stylesheet that sizes a frame, so a canvas measured through its own element would read back the size an
earlier draw wrote onto it and never re-fit. Measuring the frame keeps that on the host's side of the
precedence, where a change actually reaches it. What re-measures is a `ResizeObserver` on the container and
on each frame, with the `resize` listener kept as the fallback for a host that has none: the observer
reports a box that changed while no resize event was sent at all -- the collapsible panel shown again, the
hidden tab opened, the element appended for real -- which the listener alone could not see. Either way the
frame is re-measured, both canvases and the label layer are re-sized from it, and the scene is redrawn.
Backing store scaled by `devicePixelRatio`, CSS size kept equal to the box the frame reported. A container
that reports no layout gets no frames, keeps the renderers' own unscaled 640x480 default, and is given its
frames the moment it reports a box -- so the explorer never draws at a size no box ever reported: while a
box is gone the last real size stands rather than being replaced by an invented one, and the first box the
host reports is the first size drawn.

Every constant in the mark table means CSS pixels. Where a backing store is scaled by the device pixel
ratio, the two browser renderers multiply each of those constants into device pixels -- radii, ring and
stroke widths, the label font size and the label anchor's gap and baseline offset, and the hit radii
`pick` compares against -- so on a 2x display a 6px disc covers 12 device pixels and keeps its physical
size relative to the layout, instead of shrinking to half of it. The viewport's own fitted-scene padding
is scaled with the same ratio (`mount` states it alongside the ratio it hands the renderers), so the
margin keeps its CSS size too. The reference rasteriser and the SVG stills are unchanged by this: they
draw at ratio 1, their pixel grid being their own layout, and a ratio-2 browser draw is pinned by test
against exactly doubled geometry.

## The snapshot-path rule

The rule, stated once and cited byte for byte wherever it is implemented or measured:

A ?snapshot= value is percent-decoded exactly once and then tested as it stands: it is accepted only when the decoded value carries no "%", no C0 control or DEL, no whitespace, no backslash, no colon, no "?" and no "#", does not begin with "/", has no empty segment and no segment beginning with ".", and what is left matches one allow-list -- segments of [A-Za-z0-9_-][A-Za-z0-9._-]* joined by "/" and ending in ".json"; the page fetches "/" + that tested value and nothing else, and a value that would need repair is refused, never repaired.

The `?snapshot=` parameter is the only place a page can name a document, and that sentence is the whole
rule: it is cited here, in the comment the build writes
into `dist/index.html` (`ui/graph-explorer/scripts/bundle.mjs`), and in `scripts/serve_explorer.py` -- and
it is enumerated, for both halves of it, in one table of `{input, expect, normalised?}` rows,
`ui/graph-explorer/test/snapshot-path-vectors.json`, which this package's Node suite and the launcher's
Python test (`tests/unit/scripts/test_serve_explorer.py`) both drive. The page and the launcher are two
languages, so they are measured against one enumeration rather than against each other's prose: every row
the table rejects is refused, and every row it accepts is fetched as exactly the path the row normalises
to. The table spells the few characters that would otherwise make a committed line of it read as a local
filesystem path in one stored form -- a literal `!` as `!!`, any other character so spelled as `!` followed
by the two hex digits of its code point -- and both readers undo that one spelling as they load it, so every
row hands the rule exactly the value this paragraph names, and the rule's own single percent-decode is
untouched by it. The table carries the tab, line feed, carriage return, NUL and DEL characters raw and percent-encoded,
before a leading slash, inside a segment and before a `..`; `..`, `.`, `%2e%2e`, the twice-encoded
`%252e%252e` and a `.hidden`; a backslash and `%5c`; `//host/x.json` and `%2f%2fhost`; `http:`, `HTTP:`,
`javascript:` and `data:`; a leading `/`; `a//b.json`; `?` and `#`; a space; the non-ASCII look-alikes
U+FF0F, U+2215 and U+2044; the tab-carrying protocol-relative value and the tab-carrying traversal, verbatim; and a positive
set the rule must keep accepting.

Why the decoded form is the tested form: a query string is decoded once, so a twice-encoded traversal
arrives still encoded, and the server the page fetches from decodes the path it is given once more. A value
that still carries a "%" after the one decode is refused rather than repaired, because the second decode
would find something this rule never saw. And why the tested form is the fetched form: what survives is
ASCII, free of every character the URL parser removes or re-reads, so `"/"` and that value is what the
browser actually requests -- a root-relative URL the parser cannot rewrite, which is why no accepted value
can leave this origin or reach a file outside the server root.

## Loading: the page, its query parameter and its error element

`npm run bundle` writes `dist/`, and the `index.html` it generates links `src/explorer.css` and mounts
whatever snapshot it was pointed at. It reads the same-origin `?snapshot=` query parameter, applies the
rule above to it, and resolves the value the rule accepted against the server root; anything else is
ignored in favour of the default path `/golden/snapshot/expected_document.json`, the same file an
unparameterised page has always loaded, addressed the way the parameter addresses it. A parameter that
named something the rule refused is not the same event as no parameter at all, and the page says so: it
carries `.graph-explorer-refused-snapshot` with one fixed sentence naming the refusal and the fallback, in
both outcomes of a start-up. The refused value itself is never passed to the notice and never written
anywhere in the page, not even escaped -- a `?snapshot=` value is arbitrary bytes a caller chose.
Load and mount run inside one handler, and a rejection empties the mount container and then appends
`.graph-explorer-error` carrying `error.message` verbatim and, below it, the snapshot path the page tried;
nothing is rethrown, so a failed load is a sentence on the page rather than an unhandled rejection in the
console. A refusal is final and visible: `mount` takes its own scaffold back out of the container on any
failure during the mount -- the root, its frames, its canvases and every listener it had attached -- so the
sentence is the only thing in the container and stands at the top of the page inside a 1280x800 viewport,
never under a half-built explorer.

`StaticGraphDataSource` refuses a response whose body is not JSON with its own typed refusal and the fixed
sentence `document is not JSON` -- no excerpt, no URL, no status code in that sentence -- before any shape
check, and it judges that by the bytes rather than by a content-type header: a wrong content type is the same
refusal when the body is not JSON, and no obstacle when it is. The shape refusals are unchanged: an
unsupported `schema_version`, a missing field, a private-only citation or a mixed producer is still refused by
name, each with its own reason.

A page only a server rooted at the repository can honestly serve -- the snapshot path is addressed from the
server root -- so `scripts/serve_explorer.py` at the repository root is that server: standard
library only, over the repository root, on loopback alone. It applies the snapshot-path rule above to its
own `--snapshot` argument -- decoded once, then tested, then quoted into the URL it prints -- and refuses
a value the rule refuses with one sentence and a non-zero exit rather than printing a repaired one. It
refuses a *request* the same way rather than raising: a request path carrying an embedded NUL is answered
with `400` and one fixed sentence (`NUL_IN_REQUEST_PATH`) instead of a dropped connection, because no file
it serves has a NUL in its name and the path cannot be resolved.

## Layout

- `src/data-source.mjs` -- `GraphDataSource`, `StaticGraphDataSource`, and the refusals that run before the
  engine sees anything: a document carrying a key outside an object's closed key set, or a non-enumerable
  key, is refused by name and by route.
- `src/closed-key-sets.mjs` -- the closed key set of each object the pinned `GraphSnapshotV1` schema closes
  (`additionalProperties: false`, or `unevaluatedProperties: false` over an object's `allOf`), read from the
  schema rather than typed: `test/closed-key-sets.test.mjs` compares the two key for key. The objects the
  schema leaves open -- `presentation.node_positions` and `lens_states[].emphasis` -- are left open here too,
  so a contract-legal document is never refused.
- `src/engine.mjs` -- `Engine`, `deriveScene`.
- `src/explorer-state.mjs` -- the renderer-agnostic controller `mount` and the acceptance suite both use.
- `src/scene-projection.mjs`, `src/hit-testing.mjs` -- the projection and hit-testing math every renderer shares.
- `src/marks.mjs` -- the one mark table: what a node's disc and a relation's stroke look like, the label rule, and the emphasis predicates.
- `src/renderer2d.mjs`, `src/renderer3d.mjs` -- the Canvas2D and WebGL2 renderers (browser-only).
- `src/explorer.css` -- the explorer's own stylesheet: two views side by side above the panels, stacked below one fixed narrow width.
- `src/raster.mjs` -- the pure-JS reference rasteriser the acceptance suite and the bundle's untracked, human-viewable PNG stills use.
- `src/mount.mjs` -- the host-agnostic mount function.
- `src/provenance.mjs` -- resolves a selected node's or relation's own source references.
- `src/vocabularies.mjs` -- the closed vocabularies the engine and the acceptance suite check values against.
- `src/acceptance.mjs` -- the sixteen acceptance checks and `runAcceptanceSuite`.
- `scripts/bundle.mjs` -- builds `dist/` (untracked); with `--record`, also writes the tracked bundle record.
- `scripts/svg.mjs` -- the deterministic SVG rendering the tracked stills are made of, over the same shared projection math and the same mark table.
- `scripts/print-acceptance.mjs` -- prints the sixteen outcomes for the golden snapshot.
- `test/snapshot-path-vectors.json` -- the one vector table the snapshot-path rule is enumerated in, driven by `test/snapshot-path.test.mjs` here and by the launcher's own Python test at the repository root.
- the repository's `scripts/serve_explorer.py` -- the loopback server that serves this page from the repository root, applying the same snapshot-path rule to its `--snapshot`.

## Scripts

- `npm test` -- the platform test runner over `test/`, no network.
- `npm run bundle` -- builds `dist/` (including two human-viewable PNG stills, untracked) and nothing else: it never writes under `golden/`.
- `npm run record` -- the same build with the record switched on (`buildBundle({ record: true })`): `dist/` plus the tracked bundle record beside the golden snapshot -- `BUNDLE_MANIFEST.json`, `still-2d.svg`, `still-3d.svg` and `text-equivalent.txt` under `golden/snapshot/viewer/`. The tracked stills are SVG -- text, not pixels -- rendered from the same scene and the same projection math as the PNGs in `dist/`.
- `npm run acceptance` -- prints the sixteen outcomes for the golden snapshot.
- `python3 scripts/serve_explorer.py` -- serves the repository root over loopback and prints the URL of the built page, in its `?snapshot=` form when `--snapshot` names a path the snapshot-path rule accepts (a value it refuses ends the run with one sentence and a non-zero exit). `--port` defaults to 8731 and `0` picks a free port, `--bind` must be loopback, `--check` prints the URL without binding, and an interrupt stops it cleanly.
