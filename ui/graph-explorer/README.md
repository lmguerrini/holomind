# graph-explorer

The first consumer of the public-safe `GraphSnapshotV1`. It is built separately from the Python package
and imports only the snapshot document itself: a `GraphDataSource` (`StaticGraphDataSource`, over a
document, a file or a same-origin URL) feeds an `Engine` that derives one renderer-neutral scene model
from the document's `semantic`, `presentation`, `lens_states` and `paths`; a Canvas2D renderer and a
WebGL2 renderer draw that same scene over the same node identities, and a pure-JS reference rasteriser
draws it again, in Node, for the acceptance suite and the bundle's own untracked PNG stills (the tracked
stills beside the golden snapshot are a deterministic SVG rendering of that same scene). `mount(container, options)`
is host-agnostic: it never assumes `container` has layout, and it returns `{ state, unmount, select,
selectRelation, expand, collapse, replay, stopReplay, compare, labelOverlaps }` over a provenance drawer (for
a node or a relation), lens comparison, path replay labelled CURATED/DERIVED,
step-by-step neighbourhood expansion from the file alone, an explicit "not in this dataset" notice, a
pointer hit that resolves through the same hit test every renderer uses, and a reduced-motion path --
never a live query, never an invented node, never a re-computed layout. Every action that can be undone
carries the one that undoes it (`collapse` for `expand`, `stopReplay` for `replay`), and the three control
panels the page shows are wired to exactly those methods -- see "The three control panels" below. `state` is
the controller's own state, travelling with the methods so a host can read what the explorer currently shows
rather than remember the answers to the calls it made, and `labelOverlaps()` is the plan's own account of
the label pairs the current frame could not separate (empty for every frame with room for its names).

The engine never lays out: every position comes from `presentation.node_positions`, produced once by the
projector. The scene model never carries an epistemic field (no `claim_type`, `grounding_mode`,
`rights_class` or `epistemic_axes`) -- only ids, labels, kinds, positions, cluster and lens membership,
and per-lens emphasis in `[0, 1]`.

## Marks, emphasis and interaction

Every rendering draws from one mark table, `src/marks.mjs`: `markForNode(node, { activeLensId,
activeLensIds, selected, emphasised })` returns a node's own disc (`shape`, `radius`, `hue`, `ring`) and
`strokeForRelation` a relation's stroke. The table carries exactly one hue per member of the closed
node-kind vocabulary -- an unrecognised kind draws the vocabulary's own `UNKNOWN` tint, never a
neighbour's -- and the radius is still the shared base-plus-lens-emphasis rule the two browser renderers
always agreed on. The dark field and the light mark are unchanged: the hues are tints on it, not a palette.

The kind channel is now a measured one rather than a nominal one. Every kind hue is a light mark on the
dark field (each channel at least 150 of 255, every one at least 9.4:1 against the field) and no kind hue
reaches 3:1 against `LABEL_HUE`, so a disc never dissolves into the label on its plate -- and the sixteen
hues are packed so that the closest pair in the table, `concept` and `domain`, is 31/255 apart in the
largest channel (`|dR|`, `|dG|`, `|dB|` at once), with `tradition`/`figure` at 32 and `figure`/`diagram`
at 33. That is a floor under every kind pair a reader can be shown, checked by `test/marks.test.mjs`
against the table itself. The same rule holds for relation families, one channel further out: every family
stroke is its own family's hue in both browser renderers, the closest pair in that table is 35/255 apart,
and each of the eleven family hues clears 6.6:1 against the field it is drawn on and 5.9:1 against the
raised surface the legend sits on -- the vocabulary's own `UNKNOWN` stroke, the hue a family outside the
closed vocabulary draws in, still clears 4:1 on both. The reference rasteriser still draws the one plain
stroke, which is the frozen check's own subject and not a second opinion about the channel.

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

Each renderer draws `node.label` on a plate at the projected position offset by the mark's own radius, in a
fixed system font stack; a node the scene does not carry gets no label, and none is derived. What fits is
decided by measuring the text, not by counting its characters, and the plate is sized by the same
measurement. The two browser renderers ask the context that is about to paint the glyphs --
`ctx.measureText`, at the font size the text is drawn at -- so a plate is never narrower than the ink
inside it. A host with no font engine (the reference rasteriser, the SVG still, a scripted double in the
tests) falls back to `measureLabelTextWidthPx`, which sums a per-class advance ratio per code point --
fullwidth, wide, uppercase, narrow and default -- so even there the width is read off the text rather than
its character count. Either way the label is cut with an ellipsis at the last length whose measured width
still fits the plate, which is what keeps a label of wide glyphs inside the plate drawn for it. A label the frame leaves no room for at all is dropped rather
than drawn over another, and `planPresentation` reports exactly what it dropped. A pair the frame genuinely
cannot separate -- a perspective that leaves two nodes no position apart -- is the one case where a plate
is drawn on a collision, and it is not silent: before that fallback stands, a cluster's own name -- the one
plate seated last, into a neighbourhood its own members' marks and labels have already filled -- is offered
the same ladder stepping *outward* from its enclosure, ring by ring, and takes the first ring position that
is clear of every plate and every mark (`CLUSTER_LABEL_RING_STEPS`, twelve rings of one label gap: far
enough to reach clear canvas from any corner of a phone-sized frame, and still near enough that the name
reads as belonging to the enclosure it sits beside). Nothing already clear moves for that, so a frame that
separates all its names already seats every one of them exactly as it did and the outward rings are never
reached, and a name with nothing free out there keeps its fallback placement either way. The plan records
which pair it could not seat
(`overlaps`/`overlapPartners`, as the document's own node and cluster ids), `mount` exposes the list
through its handle as `labelOverlaps()`, and the page states it in one sentence in the deck
(`.graph-explorer-label-overlap`) whenever the list is not empty. Leaders, plates and
glyphs are painted in that order, in all three renderers, so a plate can never be drawn over by another
label's leader. The 3D view draws its labels on a transparent Canvas2D layer over the WebGL canvas,
positioned by the same projection the WebGL pass used. The SVG still's own legend stands on one plate of
the same hue, sized from its widest row: the still is exactly the frame it keys, so without it a reader
reads family names through relation strokes and enclosure outlines. Each key is pinned to its own measured
width (`textLength`, as every scene label's run is), so no key's ink leaves the block's plate whatever font
the reading device resolves. The page's own legend is a DOM panel on the raised surface and needs no plate.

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

One more thing the page says in words, and the only one it says about what it was *not* given: a document
whose `provenance.omitted_private_evidence_count` is greater than zero gets that count stated on the page,
in `.graph-explorer-omitted-evidence`, as `This document reports N private-evidence items omitted: the
viewer draws what it was given and never restores what the document kept back.` -- with `item` singular
when the count is one. The count is the
document's own -- `scene.omittedEvidenceCount`, copied through by `engine.mjs` -- and the page states it
rather than deriving one, because the whole of what the count names is what the document did not hand
over: there is nothing in the scene to count. A document that reports none gets an empty element, which
the stylesheet takes out of the layout, so a count of zero is a page with no such sentence rather than a
sentence about nothing.

## The three control panels

The three panels below the views are no longer empty boxes: `mount` fills each with one row of real,
labelled HTML controls, wired to its own methods and to nothing else.

- **Compare** (`.graph-explorer-lens-controls`) -- one `<button>` per lens state the document records,
  labelled with that lens's own id and carrying its own chosen-ness as `aria-pressed`. Pressing one lens
  draws both views under it against none; pressing a second draws both views under the two of them
  together, each view still under its own projection. A node the two lenses disagree about is drawn at the
  strongest emphasis either of them records for it (`markForNode`'s `activeLensIds`), so a reader sees what
  the pair jointly marks out and not only what each lens marks alone. The comparison is a *pair*, so a
  third press is answered
  by the panel with the sentence `two lenses are already chosen: unpick one before choosing another` rather
  than by silently replacing one of the two; pressing a chosen lens again unpicks it and redraws.
- **Replay** (`.graph-explorer-path-controls`) -- one `<button>` per path the document records, labelled
  with that path's own provenance and title (`CURATED` or `DERIVED` first, as the narration carries it),
  plus one `stop replay` button that clears the replay the same way `stopReplay()` does. Every path is
  listed; none is hidden behind a chooser.
- **Expand** (`.graph-explorer-expansion-controls`) -- `expand <id>` and `collapse <id>`, named for the
  selected node they will act on. Expand opens one recorded layer of that node's own precomputed
  neighbourhood per press; collapse closes every layer this session opened for it, so the frame goes back
  to the one it drew before the first step. With a *relation* selected rather than a node, the panel says
  a node is what it needs -- a relation is not a seed -- and invents no id to stand in for one.

Every control is operable by pointer and by keyboard: each is a native `<button>`, so Tab reaches it in
document order and Enter or Space activates it exactly as a click does, and `mount`'s own frame-level
`keydown` handler ignores any key whose target is a control (`CONTROL_TAGS`), so one keystroke never does
two things. The stylesheet gives every button a `:focus-visible` outline in `--graph-explorer-focus`, a hue
that clears 3:1 against both the raised panel and the page surface.

The controls are built once, at mount, and after that only their own pressed state and their panel's
sentences are rewritten in place -- rebuilding a panel would take the button the reader is standing on out
of the page and drop them out of the tab order at the moment their activation took effect. **No panel is
ever empty**: each carries its caption, its sentence, and the result its own last action returned
(verbatim, in the controller's own JSON spelling). A document with no lens states, no paths, or a node this
document records no neighbourhood for says so in words in the panel itself
(`this document records no lens states, so there is no lens to compare`, `this document records no paths,
so there is no path to replay`, `this document records no neighbourhood for <id>`), and with nothing
selected the expansion panel says `no node is selected: pick one in the 2D view with the pointer, or step
through them with the arrow keys, and its neighbourhood can be opened here`. Those sentences are exported
constants, so the wording is the same however the emptiness arose.

Because the controls offer only ids the document itself carries, the dataset-limit notice is reachable from
the page in one more way than before: `expand` on a real node of the scene for which the document records
no precomputed neighbourhood sets the same notice element with `not in this dataset: this document records
no neighbourhood for <id>`, and the panel's own expand button is what asks.

The generated `dist/index.html` keeps the handle `mount` returns rather than discarding it: the page's own
teardown uses it (a start-up that fails after a mount hands the explorer back through the same binding),
and it is the object every one of these controls is wired to.

`src/explorer.css` lays the explorer out in **two columns and two rows**, stacked below one fixed narrow
width. The page's height is spent where it is actually left over.
`--graph-explorer-page` is `calc(100vh - 16px)` -- the viewport less the user-agent's own 8px body margin
top and bottom -- and the root carries it as `box-sizing: border-box; height: var(--graph-explorer-page);
overflow: hidden`, so the explorer ends exactly where its viewport does. Inside, the rows are
`minmax(0, 1fr) minmax(0, var(--graph-explorer-deck-row))`: the first is the room the deck's row left, and
the second is the deck's row, which is the deck's **own measured content** -- `max-content` until `mount`
measures it, then the pixels it measured, clamped to the room the root has left once the views' row has its
160px floor. The deck's row is a ceiling on its content, never a share of the page: a host whose panels
carry more than the room allows gets a scrolling deck, a host whose panels carry less gets exactly their
height and no painted emptiness beside them. Neither row is measured from what a single panel carries, so
no selection, refusal or longer legend can move a frame: the 3D frame takes the first row, and the 2D frame
spans both rows in the narrow column (`grid-row: 1 / span 2`). The 2D view's fit is per-axis, so it fills
whatever box it is given; the 3D frame asks for no shape of its own -- `width` and `height` are the cell's
own and `aspect-ratio` is `auto` -- so the pane is painted to the edges of the room the grid gave it and the
uniform fit is applied inside that box (see "Fitting the two views" below).

The deck's row is what the page's promise is stated against. At the two shipped geometries (1280x800,
1400x1400) it measures 419px and 391px, the height of the legend and all four control panels as the browser
lays them out, and both readings clear the legend's own measured 50.8px -- so the one panel a reader must
not have to scroll for, the legend the deck carries first, stands whole on arrival with the whole of the
rest of the deck under it, and the deck's box is exactly its content rather than anything the page can make
a panel stand below. A page taller than the deck needs gives the extra height to the frames; a page shorter
than the deck's own content is the one case that scrolls, and that scroll is the deck's own and marked.

The deck paints the raised surface across its whole box. Its panels are not the only thing in it: the flex
gaps between them are the deck's own, and two of the panels the deck carries -- the legend, and the
omitted-evidence sentence -- are lines of text rather than raised cards and declare no background of their
own, so a transparent deck shows the page's background through the gaps and through both of them. Painted,
the room the panels do not fill is the column's own surface, and what is left of the page surface inside
the root is the grid's own chrome -- the root's 8px padding ring, the two 8px gaps, and the strip of the 3D
frame's own cell the drawing's shape does not reach (102.7px either side of the frame at 1280x800; the
445.1px below it at 1400x1400). A browser reading of the shipped page puts the largest connected region of
it at 3.9% of the root's area at 1280x800 and 2.7% at 1400x1400, both inside the 5% the bare-region outcome
allows at the geometry it names.

A deck whose panels carry more than its box scrolls inside that box, and the overflow is marked **at rest**
by the page's own scroll marker rather than left to the platform: a host whose scrollbars are overlays draws
none until the box is scrolled, so a panel standing whole with its content continuing below the fold would
read exactly like a panel that simply ends. The deck keeps `overflow-y: scroll` with a thin, coloured
scrollbar (`scrollbar-width`/`scrollbar-color`, plus the `::-webkit-scrollbar` rules for Chromium) *and*
carries a marker of its own -- `.graph-explorer-scroll-marker`, a bar in the same hues the platform bar is
asked for, placed by the grid in the deck's own cell rather than inside it (an absolutely positioned child
of a scroll container scrolls away from the edge it exists to report) and painted from the box's own
`clientHeight`/`scrollHeight`/`scrollTop` on every draw and on every scroll. The thumb is the box's own
share of its content, held to at least 16px so a long list still shows something, and sits at the reader's
own fraction of the distance the box has left to scroll; a box that does not overflow is marked as not
overflowing and given no thumb geometry at all.

The one panel that may scroll inside itself is the provenance drawer, capped at
`--graph-explorer-drawer-max` (the deck's row less the legend's own room and the gap above it) with a container of
its own inside it (`.graph-explorer-provenance-drawer-scroll`) and a second marker of the same shape
positioned against the panel, outside that container -- so a drawer taller than the space it has is read
whole by scrolling the drawer, with its own affordance standing at the panel's edge rather than moving with
the list under it. A selection the controller does not find leaves the drawer empty, and the stylesheet's
`:empty` rule then takes the panel -- container and marker with it -- out of the deck.

Nothing in the root scrolls and nothing leaves it (`overflow: hidden`), and the root is the containing block
for everything it holds, so a panel's own out-of-flow child is clipped by it rather than positioned against
the page -- the page's own scroll range is zero in every state. Every panel in the deck is content-sized and
`flex-shrink: 0`, so a crowded deck scrolls rather than squashing a panel or pushing the views above it: a
keyboard reader reaching a control inside the deck scrolls the deck, and focus moving through the panels
moves nothing above them. A panel the page has nothing to say in is not laid out at all
(`.graph-explorer-provenance-drawer:empty`, `.graph-explorer-dataset-limit-notice:empty`,
`.graph-explorer-omitted-evidence:empty`, `.graph-explorer-legend:empty` -- `display: none`), so a state the
page has no sentence for cannot stand there as an empty bordered box.

**Below 720px the explorer is one column, and the page scrolls.** The root releases the page bound
(`height: auto; max-height: none; overflow: visible`), the grid becomes a single `1fr` column with three
definite rows (`420px 420px auto`), and every child of the root is re-placed into that column
(`grid-column: 1 / -1`) -- the two view frames *and* the panel deck. Releasing the placement on the frames
alone is not enough: a child left at `grid-column: 2` in a one-column grid does not sit in a second column,
it makes one, an implicit track that takes the room it needs while the declared `1fr` beside it collapses to
zero. The frames, which span `1 / -1` of the *declared* grid, then measure that zero-width track and every
canvas in them stays at the browser's own 300x150 default with nothing drawn. With the whole column
declared, the 2D view is the first stacked row, the 3D view the second and the deck the third, each view
with a definite height of its own.

Nothing scrolls inside anything on this host: neither the deck nor the drawer scrolls, and both painted
markers are hidden, because a marker says a box holds more than it shows and this host has no such box. The
page's own vertical scroll is how a reader reaches the deck, and it is the only width at which the page
scrolls at all: at 1280x800 and 1400x1400 the root's height is still `calc(100vh - 16px)` with
`overflow: hidden`, and the document's own scroll range is zero in every state.

## Fitting the two views

The 2D view's fit is the projection's own: each axis is scaled to its own extent, so the drawing fills
whatever box the frame is given. The 3D view's fit is **uniform** -- one scale and one translation, applied
to all three axes together (`src/viewport-fit.mjs`) -- because a per-axis stretch of a perspective
projection distorts the camera's own view rather than fitting it. The deliberate difference is why the two
views are given different boxes: the uniform fit's margin is measured against the drawing dimension
(`min(width, height, width * spanY / spanX)`), so a frame taller than the cloud's own proportion letterboxes
the drawing at its centre rather than shrinking it to fit the long axis, and the 3D column is the wider of
the two so that letterbox is as shallow as the drawing's proportion allows. The frame itself is the whole of
the cell the grid cuts for it -- `width: 100%`, `height: 100%`, `aspect-ratio: auto`, stretched on both axes
-- so the pane reaches the edges of the room the deck's row released and the only room left inside it is the
drawing's own margin. Sizing the frame to the drawing's own proportion instead -- deriving its width from
`--graph-explorer-scene-aspect` and the views' row's height -- is a box that cannot fill its cell: 511.5px of
a 716.88px cell at 1280x800 and 524.16px of a 969.3px one at 1400x1400, with 7.07% and 18.26% of the root
left as flat surface beside or below the pane. The frame's two
inputs are the column and the row, and neither can be reached by a panel's content or by a selection -- so
the frame never changes size when panel content does. Inside it the drawing's ink spans 87.2% x 92.4% of the
frame at 1280x800 (625x315 of 716.88x341) and 92.8% x 59.4% at 1400x1400 (730x576 of 786.25x969.3); the
second of those is the letterbox the uniform fit leaves in a pane taller than the cloud's own proportion --
room inside the frame the view owns, not room the layout left bare.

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
- `src/explorer.css` -- the explorer's own stylesheet: the 2D view in one column across both rows, the 3D view and the panel deck stacked in the other in a row each, the two painted scroll markers; below the one fixed narrow width the same three parts are a single column -- 2D view, 3D view, deck -- that the page scrolls vertically.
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

**The Node major is pinned, and the bundle is byte-sensitive to it.** The repository root carries a
`.nvmrc` naming the major this package is built with (**24**, the `v24.x` line). `dist/` and the tracked
record under `golden/snapshot/viewer/` are byte-deterministic *for a given Node major and nothing else*:
`npm run bundle` and `npm run record` write the bytes they compute, and the digests they record -- in
`BUNDLE_MANIFEST.json`, over `dist/` and over every file the record lists -- are digests of those bytes. A
different Node major can change what the build's own text formatting and JSON serialisation produce, so a
build run under another major can leave `dist/` and the record disagreeing with each other even though no
source file changed. Build, record and verify under the pinned major: `nvm use` at the repository root
before running either script.
