# HoloMind

HoloMind is a Knowledge & Meaning Engine built around a vision of deeper unity within the diversity of human knowledge. Resonating with the ideal of *Prisca Sapientia*, it seeks to carry forward its enduring inquiry into universal principles through contemporary computation—connecting source-grounded knowledge, mathematical structures and symbolic traditions without erasing their differences. Inspired by *Indra’s Pearls*, HoloMind makes these relationships explorable as an interconnected universe, where every part opens onto a larger whole.

<p align="center">
  <img src="assets/screenshots/holomind-indra-stellar-3d.webp" alt="The whole public graph appears in 3D inside nested translucent HoloMind, domain and inner pearls, with labels and controls hidden." width="100%">
</p>

<p align="center"><em>Knowledge as a whole made of connected parts.</em></p>

Unlike a conventional knowledge database or graph viewer, HoloMind keeps the evidence behind a claim, the interpretations placed upon it and its place within a larger whole distinct and inspectable. Byte-range provenance lets a reader find the material behind a claim; interpretation never overwrites that evidence. Four Lenses offer different readings of the same approved record, while Indra gives its parts and wholes a spatial form. HoloMind also derives source-grounded artifact specifications that generative systems can build from.

## Source-grounded knowledge and four Lenses

The canon is HoloMind’s shared, source-grounded record. It models works, editions, manifestations, passages and figures. Admitted sources are stored by content digest and split deterministically into passages; citations resolve to byte ranges. A rights gate checks what may be used where. This lets a citable claim point to the source content and the exact portion on which it rests.

The engine can propose candidate assertions from passages. A candidate becomes an approved assertion only when a person records a decision to approve it; a candidate can also be rejected or deferred. Approved assertions can link more than two participants and carry typed epistemic status, including an explicit “unknown.” There is no single truth score. Approval records a decision within the canon; it does not claim historical attestation. The application states that distinction on every assertion.

A Lens is an interpretive reading computed over this common canon. The Lullian Combinatory, Pythagorean Harmony, Brunian Memory and Yi Jing Transformation Lenses emphasise different relationships. None adds, removes or reweights canonical relations. Symbolic registries hold the primitives, operators and topologies associated with Llull, the Pythagorean tradition, Bruno and the Yi Jing. The reader can change perspectives while the approved record and its provenance remain in place.

## Indra: part and whole

*Indra’s net*, after the Huayan tradition, provides the graph’s global part–whole structure. It is distinct from the Lenses. Nested translucent pearls present the HoloMind whole, its domains, the works and symbolic registries within them, and individual assertions. Each node can act as a portal into its containing context.

This structure makes scale part of the reading experience. A relationship can be seen within a work or registry, then within a domain, then within the wider graph. The containing pearls show where a part belongs without reducing it to its surroundings.

<p align="center">
  <img src="assets/screenshots/holomind-indra-domain-3d.webp" alt="An oblique 3D view centres on a domain pearl devoted to combinatorial knowledge, with its member nodes in inner pearls and neighbouring domain pearls below." width="100%">
</p>

<p align="center"><em>A closer view into the structures of combinatorial knowledge.</em></p>

<p align="center">
  <img src="assets/screenshots/holomind-indra-inner-pearls-3d.webp" alt="Inside the domain, a work and its approved assertions occupy the left pearl, while the Lullian registry and its elements occupy the right, with relations between them." width="100%">
</p>

<p align="center"><em>Relationships unfold within relationships.</em></p>

The same projection can be read without the depth of the 3D view. Its 2D view brings the graph’s approved relations and pearl containment into a single plane.

<p align="center">
  <img src="assets/screenshots/holomind-stellar-2d.webp" alt="The whole public graph appears in 2D at full relation detail, showing all nodes, approved relations and pearl containment links with labels and controls hidden." width="100%">
</p>

<p align="center"><em>The same knowledge, seen through its underlying relational structure.</em></p>

The viewer offers interactive 2D and 3D exploration. A reader can select a Lens, adjust detail, search by label or canonical id, and open a node’s source, citation and epistemic fields. Pearl navigation provides Back and Home controls, while keyboard access and a presentation mode support other ways to explore.

## Conceptual architecture

This diagram shows the flow of knowledge through HoloMind, not its files.

```mermaid
flowchart TD
    SRC("Sources") --> PAS("Passages with byte-range provenance")
    PAS --> CAN("Candidate assertions")
    CAN -->|"human review"| CANON("Canon: approved N-ary assertions")
    CANON --> LENS("Four Lenses")
    CANON --> INDRA("Indra: part and whole")
    LENS --> PROJ("Verified projections")
    INDRA --> PROJ
    PROJ --> INT("Internal, local only")
    PROJ --> PUB("Public, filtered before export")
    INT --> VIEW("2D and 3D viewer")
    PUB --> VIEW
    CANON --> SPEC("Artifact specifications")
    LENS --> SPEC
    SPEC --> GEN("Generative systems")
    classDef default stroke:#8b949e,stroke-width:1px
```

## Inside HoloMind — System Architecture

This repository is a partial public showcase of HoloMind’s authentic development history. Its published Python modules are public examples and import successfully; the complete private system is not runnable here. The private corpus, distillation sources, most of the distillation pipeline’s implementation, integration implementation and associated tests remain outside this release. The canonical model (`domain/`) depends on no other engine module, and every other engine module builds on it.

```text
holomind/                # curated architecture; some files are published here
├── src/holomind/        # the Python engine
│   ├── domain/          # canonical model, in five layers
│   ├── persistence/     # PostgreSQL, append-only migrations
│   ├── provenance/      # digests, byte-range locators, citation checks
│   ├── corpus/          # admitted sources and their passages
│   ├── distiller/       # candidate assertions, human approval
│   ├── epistemic/       # epistemic axes and reading modes
│   ├── mathesis/        # symbolic registries, Lens runtime
│   │   ├── lenses/      # Lullian, Pythagorean, Brunian, Yi Jing
│   │   └── topologies/  # wheels, tables, ratios, networks
│   ├── retrieval/       # passage retrieval, derived paths
│   ├── projection/      # graph snapshots, public filter, verifier
│   └── spec/            # artifact specifications
├── ui/graph-explorer/   # earlier 2D/3D explorer of the snapshots
├── contracts/           # pinned shared data contracts
├── tests/               # unit, ingestion, contract, provenance
├── golden/              # golden expectations and snapshots
├── fixtures/            # test fixtures
└── docs/architecture/   # architecture decision records
```

The interactive viewer in the screenshots is a separate TypeScript package, also maintained privately.

## Public Repository — Contents

This partial public showcase preserves HoloMind’s authentic development history, including the original dates of published commits; each filtered commit states how many of its files are published. It contains published Python modules, an earlier graph explorer, documentation, contracts, synthetic fixtures, golden expectations, test files, this README and four screenshots. The published modules import successfully. Without a database, 1,257 published Python tests pass (1 is skipped) locally with `pytest -m "not database"` (Python 3.12), and 287 viewer tests pass with `node --test` in `ui/graph-explorer/` (Node 24; 5 are skipped); the 422 database tests need a local PostgreSQL and were not run for this release. These results apply to the latest commit only: earlier commits are not runnable snapshots, and in 93 of the 103 earlier commits published modules import parts of the distillation pipeline that are not published. No continuous-integration workflow is published. The private corpus, distillation sources, most of the distillation pipeline’s implementation, integration implementation and associated tests remain outside this release; the complete private system is not runnable from this repository.

```text
.
├── .env.example
├── .gitignore
├── .nvmrc
├── README.md
├── pyproject.toml
├── uv.lock
├── assets/screenshots/  # four application renders
├── contracts/           # pinned contracts and fixtures
├── docker/              # compose configuration
├── docs/                # architecture, contracts and corpus documentation
├── fixtures/            # synthetic domain, handoff, retrieval and snapshot fixtures
├── golden/              # expectations and snapshots
├── src/holomind/        # published Python modules
├── tests/               # published test files and fixtures
└── ui/graph-explorer/   # earlier graph explorer
```

## Engineering evidence and limitations

The public projection shown here has **120 nodes**: 12 domains, 18 works, 11 symbolic registries, 44 approved assertions, 33 registry elements and 2 source records. Its **103 relations** are all approved canon: 65 *encodes*, 18 *cites*, 17 *corresponds-to* and 3 *combines-with*. It has no exploratory relations. The 2D image shows all 103 approved relations and 108 pearl containment links.

The engine produces an internal projection for local use and a public projection that excludes private records, restricted passages and private-only sources before export. A verifier checks integrity, coverage, provenance, Lens provenance against the runtime, and privacy. It performs **12,225 privacy checks** on the public projection.

In the current release, **4,087 engine tests** pass, alongside contract tests, golden-snapshot gates and negative-control checks. The viewer has **2,322 unit tests with 0 failures**; all **52 of 52 reference views** match for pixel identity and fidelity. Its bundle rebuilds byte-for-byte from its package. The engine uses Python 3.12+ and PostgreSQL with psycopg 3. The viewer uses TypeScript, three.js, React with react-three-fiber, Sigma.js and graphology; it is built with esbuild and tested with Node’s test runner and Playwright.

All four images are real renders of the application on the public projection, with labels and controls hidden.

The installed `holomind` command offers `version`, `layers`, `verify-spec`, `verify-snapshot`, `golden-gates` and `snapshot-controls`. In this public repository `verify-spec`, `golden-gates` and `snapshot-controls` have no implementation, because the code they call is private: they exit with status 2, also in a clone of this repository. `verify-snapshot` needs the pinned contract verifier to be located through `HOLOCONTRACTS_ROOT`; without it, it exits with status 2.

The following work remains:

- Holographic Path replay and its timeline in the viewer. The engine can derive paths over existing approved relations, but the viewer does not show them yet.
- A “One Seed / Four Lenses” comparison. The public data has no seed reached by all four Lenses.
- Per-node facet bundles and budgeted recursive expansions in the viewer.
- A static, server-less public website.
- Polished phone and tablet layouts; the current layouts are usable.

## HoloVision

HoloMind is a software project in its own right and forms part of the wider HoloVision ecosystem of artistic research. HoloVision provides the vision; HoloMind develops knowledge, sources, relations and meaning; HoloGenesis concerns transmodal translation and generation; and HOLOiVERSE is the artistic and experiential horizon. HoloMind’s source-grounded artifact specifications offer a way for knowledge to inform generative systems within that wider ambition.

© 2026 Lorenzo Guerrini. All rights reserved.
