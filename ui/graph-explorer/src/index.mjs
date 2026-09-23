/** Public surface of the graph explorer: one static consumer of a GraphSnapshotV1 document, built and
 *  tested apart from the Python package that produces one. */
export const VIEWER_VERSION = "0.1.0";

export { GraphDataSource, StaticGraphDataSource } from "./data-source.mjs";
export { Engine, deriveScene } from "./engine.mjs";
export { createExplorerController, NOT_IN_DATASET_NOTICE } from "./explorer-state.mjs";
export { mount, EMPTY_STATE_SENTENCE } from "./mount.mjs";
export { markForNode, strokeForRelation } from "./marks.mjs";
export { nodeSourceReferences, relationSourceReferences } from "./provenance.mjs";
export { render as referenceRaster, LIT_PIXEL_FLOOR } from "./raster.mjs";
export { createRenderer2D } from "./renderer2d.mjs";
export { createRenderer3D } from "./renderer3d.mjs";
export { runAcceptanceSuite, countByOutcome } from "./acceptance.mjs";
