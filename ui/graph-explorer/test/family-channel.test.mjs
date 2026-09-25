/** The family channel and its key: every relation family the document carries is stroked in its own hue,
 *  each hue clears the 3:1 a non-text channel needs against the surface it is drawn on, and the legend
 *  beside the frame names exactly the kinds and families that frame draws, in the very hues the marks were
 *  drawn in -- in the mounted explorer and in the still alike.
 *
 *  The channel is only useful if a reader can read it back, so the three claims are held together: the
 *  table covers the closed vocabulary with one hue per family and no two alike (a family can never borrow a
 *  neighbour's colour, and an unrecognised one falls back to the vocabulary's own "not recorded" stroke
 *  rather than to a family's), the hues are legible on the field they are drawn on, and the legend is built
 *  from the same reading of the scene the renderers draw from -- the same members, in the same order, with
 *  the mark table's own answer for each. A legend that disagreed with the frame would be worse than none:
 *  it would state, with the authority of a key, something the picture does not say.
 *
 *  The family channel is opt-in in the mark table (`strokeForRelation`'s `familyHue`), because the
 *  reference rasteriser's drawn edge colour is pinned by a frozen acceptance check that requires one
 *  colour per render across every camera preset (A-16, `src/acceptance.mjs`, which may not be touched). The
 *  two browser views and the still opt in; the raster keeps the plain stroke, and the last test here pins
 *  that the opt-in is the only difference. */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import { mount } from "graph-explorer/src/mount.mjs";
import { createExplorerController } from "graph-explorer/src/explorer-state.mjs";
import { LEGEND_GROUP_OPEN, renderSVG } from "graph-explorer/scripts/svg.mjs";
import { packagePath } from "graph-explorer/scripts/repo-paths.mjs";
import {
  BACKGROUND_HUE,
  CLUSTER_OUTLINE_HUE,
  LABEL_HUE,
  LABEL_LEADER_HUE,
  MARK_HUE_BY_KIND,
  RELATION_HUE_BY_FAMILY,
  RELATION_STROKE_HUE,
  coversNodeKindVocabulary,
  coversRelationFamilyVocabulary,
  hueForKind,
  hueForRelationFamily,
  innerMarkForKind,
  legendMembersOf,
  strokeForRelation,
} from "graph-explorer/src/marks.mjs";
import { GRAPH_NODE_KINDS, GRAPH_RELATION_FAMILIES } from "graph-explorer/src/vocabularies.mjs";

import { createFakeContainer } from "./support/fake-dom.mjs";
import { loadGoldenDocument } from "./support/golden.mjs";

/** The contrast ratio between two hues, as WCAG defines it -- the same measurement the label suite makes,
 *  and the one that answers "can this ink be read on this surface". */
function contrastRatio(one, other) {
  const luminance = (hue) => {
    const value = Number.parseInt(hue.slice(1), 16);
    const channels = [(value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff].map((channel) => {
      const fraction = channel / 255;
      return fraction <= 0.03928 ? fraction / 12.92 : ((fraction + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
  };
  const [lighter, darker] = [luminance(one), luminance(other)].sort((a, b) => b - a);
  return (lighter + 0.05) / (darker + 0.05);
}

/** The colour the stylesheet paints the surface the legend sits on, read from the stylesheet itself so the
 *  contrast a reader actually gets is the number this suite measures. */
async function surfaceHue() {
  const css = await readFile(packagePath("src", "explorer.css"), "utf8");
  const match = /--graph-explorer-surface:\s*(#[0-9a-fA-F]{6})\s*;/.exec(css);
  assert.ok(match, "explorer.css no longer declares the surface the legend's swatches are read against");
  return match[1];
}

function walk(element) {
  return [element, ...element.children.flatMap((child) => walk(child))];
}

function findByClass(container, className) {
  return walk(container).find((element) => element.className === className) ?? null;
}

async function goldenScene() {
  return createExplorerController(await loadGoldenDocument()).scene;
}

test("the table gives every relation family its own hue, and covers the vocabulary the schema closes", () => {
  assert.equal(
    coversRelationFamilyVocabulary(RELATION_HUE_BY_FAMILY),
    true,
    "the family table no longer carries exactly one entry per member of the closed relation-family vocabulary",
  );
  assert.equal(Object.keys(RELATION_HUE_BY_FAMILY).length, GRAPH_RELATION_FAMILIES.length);
  assert.equal(coversNodeKindVocabulary(MARK_HUE_BY_KIND), true, "the kind table no longer covers the closed node-kind vocabulary");

  const entries = Object.entries(RELATION_HUE_BY_FAMILY);
  const hues = entries.map(([, hue]) => hue);
  assert.equal(new Set(hues).size, hues.length, `two relation families share a hue: ${JSON.stringify(RELATION_HUE_BY_FAMILY)}`);
  // The plain stroke is the vocabulary's own "not recorded" answer, and it is the one hue a *named* family
  // may not draw in: a family drawn in it would be indistinguishable from a family the document does not
  // record, which is the one confusion the channel exists to prevent.
  for (const [family, hue] of entries) {
    if (family === "UNKNOWN") continue;
    assert.notEqual(hue, RELATION_STROKE_HUE, `${family} draws in the vocabulary's own "not recorded" stroke`);
  }
  // A family outside the vocabulary is drawn as UNKNOWN's own hue and never as a neighbour's: the fallback
  // is the vocabulary's answer, not a guess among the table's entries. That it is no *other* family's hue
  // as well follows from the table's hues being pairwise distinct above -- UNKNOWN is one of its entries,
  // and a second entry sharing its hue would have failed there.
  assert.equal(hueForRelationFamily("no-such-family"), RELATION_HUE_BY_FAMILY.UNKNOWN);
  assert.equal(hueForKind("no-such-kind"), MARK_HUE_BY_KIND.UNKNOWN);
});

test("in this document every relation is drawn in its own family's hue, and the raster keeps the plain stroke", async () => {
  const scene = await goldenScene();
  const { families } = legendMembersOf(scene);
  assert.ok(families.length >= 2, "the golden document carries too few families for the channel to be visible at all");
  assert.equal(
    new Set(families.map(hueForRelationFamily)).size,
    families.length,
    "two of the document's own families resolve to the same hue",
  );
  for (const edge of scene.edges) {
    assert.equal(
      strokeForRelation(edge, { familyHue: true }).hue,
      hueForRelationFamily(edge.family),
      `${edge.id}: the drawn stroke is not its own family's hue`,
    );
    assert.equal(
      strokeForRelation(edge).hue,
      RELATION_STROKE_HUE,
      `${edge.id}: the plain stroke -- the one the frozen reference check reads -- changed with the family`,
    );
  }
  // The emphasis stays its own channel: a relation singled out draws in the emphasis hue whatever family it
  // belongs to, so the two channels are never read as each other.
  const emphasised = strokeForRelation(scene.edges[0], { familyHue: true, emphasised: true });
  assert.notEqual(emphasised.hue, hueForRelationFamily(scene.edges[0].family));
  assert.notEqual(emphasised.hue, RELATION_STROKE_HUE);
});

test("every family hue clears 3:1 against the field it is drawn on and the surface the legend sits on", async () => {
  const surface = await surfaceHue();
  // The check is not vacuous: the fault recorded was a label read over a light mark rather than over its own
  // plate, and the closest a kind's hue now comes to the label ink is still well under the threshold. The
  // pair is found in the table rather than named, so the assertion cannot go stale when a hue moves.
  const [closestKind, closestRatio] = Object.entries(MARK_HUE_BY_KIND).reduce(
    (worst, entry) => (contrastRatio(LABEL_HUE, entry[1]) < worst[1] ? [entry[0], contrastRatio(LABEL_HUE, entry[1])] : worst),
    ["", Infinity],
  );
  assert.ok(
    closestRatio < 3,
    `the contrast helper does not see the label ink against the closest kind hue (${closestKind} at ${closestRatio.toFixed(2)}:1): the pair the plate exists to fix is invisible to this test`,
  );
  for (const [family, hue] of Object.entries(RELATION_HUE_BY_FAMILY)) {
    for (const [name, background] of [["the field the marks are drawn on", BACKGROUND_HUE], ["the surface the legend sits on", surface]]) {
      const ratio = contrastRatio(hue, background);
      assert.ok(ratio >= 3, `${family}'s hue ${hue} is ${ratio.toFixed(2)}:1 against ${name}, under the 3:1 a non-text channel needs`);
    }
  }
  // The same measurement for the document's own families, so the numbers above are not only about a table.
  const scene = await goldenScene();
  for (const family of legendMembersOf(scene).families) {
    const ratio = contrastRatio(hueForRelationFamily(family), BACKGROUND_HUE);
    assert.ok(ratio >= 3, `this document's ${family} hue is ${ratio.toFixed(2)}:1 against the field`);
  }
});

test("the mounted explorer keys the kinds and families its own frame draws, in the marks' own hues", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });

  const legend = findByClass(container, "graph-explorer-legend");
  assert.ok(legend, "the explorer mounts without a legend");
  const groups = legend.children.filter((child) => child.className === "graph-explorer-legend-group");
  const { kinds, families } = legendMembersOf(scene);
  assert.deepEqual(
    groups.map((group) => group.children[0].textContent),
    ["node kinds", "relation families"],
    "the legend's two groups are not the node kinds and the relation families",
  );
  const expected = [kinds, families];
  const hueFor = [hueForKind, hueForRelationFamily];
  groups.forEach((group, index) => {
    const entries = group.children.slice(1);
    assert.deepEqual(
      entries.map((entry) => entry.children[1].textContent),
      expected[index],
      "the legend names different members from the ones the scene carries",
    );
    entries.forEach((entry, position) => {
      const member = expected[index][position];
      const swatch = entry.children[0];
      assert.equal(swatch.style.background, hueFor[index](member), `the legend's ${member} swatch is not the hue the marks draw in`);
      assert.equal(
        swatch.getAttribute("title"),
        `${member} ${hueFor[index](member)}`,
        `the legend's ${member} swatch does not state the member and hue it stands for`,
      );
    });
  });
  // Nothing the document does not draw is listed: a kind or a family the frame carries no member of is not
  // in its key, so a reader can never look up a colour that is not on the screen.
  const listed = groups.flatMap((group) => group.children.slice(1).map((entry) => entry.children[1].textContent));
  assert.deepEqual(
    listed.sort(),
    [...kinds, ...families].sort(),
    "the legend lists a member the frame does not draw, or misses one it does",
  );
  assert.ok(!listed.includes("domain") && !listed.includes("opposes"), "the legend lists a vocabulary member this document does not carry");
  explorer.unmount();
});

test("a kind's legend swatch carries that kind's own inner mark, clipped from the mark table's own vertices", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });

  const legend = findByClass(container, "graph-explorer-legend");
  const groups = legend.children.filter((child) => child.className === "graph-explorer-legend-group");
  const { kinds, families } = legendMembersOf(scene);

  const punchedOf = (entry) => entry.children[0].children.filter((child) => child.className === "graph-explorer-legend-inner");
  const kindEntries = groups[0].children.slice(1);
  assert.deepEqual(
    kindEntries.map((entry) => entry.children[1].textContent),
    kinds,
    "the legend's kind rows are not the kinds the scene carries",
  );
  kindEntries.forEach((entry, index) => {
    const kind = kinds[index];
    const swatch = entry.children[0];
    const glyphs = innerMarkForKind(kind).polygons;
    const punched = punchedOf(entry);
    // One span per polygon of the kind's own glyph, each clipped to that polygon in percentages of the
    // swatch's own box -- the swatch's half-size standing where a mark's radius stands, so the legend draws
    // the mark's glyph and not a second drawing of the same idea.
    assert.equal(punched.length, glyphs.length, `${kind}'s swatch carries a different number of glyph polygons from the table's own`);
    punched.forEach((span, polygonIndex) => {
      assert.equal(span.style.background, BACKGROUND_HUE, `${kind}'s inner mark is not drawn in the field's own colour`);
      assert.equal(
        span.style.clipPath,
        `polygon(${glyphs[polygonIndex]
          .map(([x, y]) => `${(50 + 50 * x).toFixed(2)}% ${(50 + 50 * y).toFixed(2)}%`)
          .join(", ")})`,
        `${kind}'s swatch is not clipped to that kind's own glyph`,
      );
    });
    // The hue channel is untouched by the second one: the swatch still stands for the mark's tint, and the
    // title still states the member and its hue for a reader who cannot read the colour at all.
    assert.equal(swatch.style.background, hueForKind(kind));
    assert.equal(swatch.getAttribute("title"), `${kind} ${hueForKind(kind)}`);
  });

  // A relation carries no kind, so a family's swatch is left exactly as it was: a plain square in the
  // family's hue, with nothing punched through it.
  const familyEntries = groups[1].children.slice(1);
  assert.deepEqual(
    familyEntries.map((entry) => entry.children[1].textContent),
    families,
    "the legend's family rows are not the families the scene carries",
  );
  for (const entry of familyEntries) {
    assert.deepEqual(punchedOf(entry), [], `${entry.children[1].textContent}'s swatch grew a kind channel it has no kind for`);
  }
  explorer.unmount();
});

test("the still keys the same members in the same hues, and its legend is the last group in the document", async () => {
  const scene = await goldenScene();
  const svg = renderSVG(scene, { mode: "2d" });
  const open = svg.indexOf(LEGEND_GROUP_OPEN);
  assert.ok(open !== -1, "the still carries no legend group");
  const legend = svg.slice(open);
  assert.ok(
    svg.slice(0, open).includes("<circle"),
    "the legend group is not the last group in the still: a scene mark is drawn after it",
  );
  assert.equal(svg.trimEnd().endsWith("</svg>"), true);

  const { kinds, families } = legendMembersOf(scene);
  for (const [member, hue] of [
    ...kinds.map((kind) => [kind, hueForKind(kind)]),
    ...families.map((family) => [family, hueForRelationFamily(family)]),
  ]) {
    assert.ok(legend.includes(`width="9" height="9" fill="${hue}"`), `the still's legend draws no ${member} swatch in ${hue}`);
    assert.ok(legend.includes(`fill="${hue}">${member}</text>`), `the still's legend names ${member} in no hue`);
  }
  // The reading is one: the still's key and the mounted explorer's key name the same members.
  const document = await loadGoldenDocument();
  const { container } = createFakeContainer();
  mount(container, { document, reducedMotion: true });
  const mounted = findByClass(container, "graph-explorer-legend");
  const mountedNames = mounted.children
    .filter((child) => child.className === "graph-explorer-legend-group")
    .flatMap((group) => group.children.slice(1).map((entry) => entry.children[1].textContent));
  assert.deepEqual([...kinds, ...families], mountedNames, "the still and the explorer key different members");
});

test("the browser views draw the family channel: every relation in its family's hue, and the raster does not", async () => {
  const document = await loadGoldenDocument();
  const scene = createExplorerController(document).scene;
  const { families } = legendMembersOf(scene);
  const familyHues = new Set(families.map(hueForRelationFamily));
  const annotationHues = new Set([CLUSTER_OUTLINE_HUE, LABEL_LEADER_HUE]);

  // The 2D view: every relation stroked once, in its own family's hue, and nothing else stroked in a hue
  // that is neither a family's nor an annotation's.
  const { container } = createFakeContainer();
  const explorer = mount(container, { document, reducedMotion: true });
  const strokes = findByClass(container, "graph-explorer-view-2d").getContext("2d").strokes;
  const byFamily = strokes.filter((stroke) => familyHues.has(stroke.strokeStyle));
  assert.equal(byFamily.length, scene.edges.length, "the 2D view did not stroke one relation per relation in a family hue");
  for (const stroke of strokes) {
    assert.ok(
      familyHues.has(stroke.strokeStyle) || annotationHues.has(stroke.strokeStyle),
      `the 2D view stroked ${stroke.strokeStyle}, which is neither a family's hue nor an annotation's`,
    );
  }
  explorer.unmount();

  // The still: the same channel, one `<line>` per relation, each carrying its family's hue.
  const svg = renderSVG(scene, { mode: "2d" });
  const lineStrokes = [...svg.matchAll(/<line [^/]*\/>/g)].map((match) => /stroke="(#[0-9a-f]{6})"/.exec(match[0])?.[1] ?? "inherited");
  assert.equal(lineStrokes.length, scene.edges.length, "the still draws a different number of relation lines from the relations it was given");
  for (const hue of lineStrokes) {
    assert.ok(familyHues.has(hue), `a still's relation line is stroked ${hue}, which is not one of the document's family hues`);
  }

  // What the third renderer that reads this table draws is pinned where it belongs: the 3D view's own
  // suite asserts the colours the GPU was asked for, one per family, and the parity suite asserts the
  // reference rasteriser's plain stroke. The claim here is the one both rest on -- that the hues come from
  // this one table and nowhere else.
});
