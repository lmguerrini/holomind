# graph-explorer

The first consumer of the public-safe `GraphSnapshotV1`. It is built separately from the Python package and imports only
the snapshot contract. Its architecture is fixed by design: a `GraphDataSource` (static first), an engine that
derives a renderer-neutral scene model with a deterministic, seeded layout, and renderers (2D first, 3D over the same
semantic identities) mounted through a host-agnostic `mount(container, options)`.

Nothing is rendered yet: this is the buildable scaffold whose test runs with the platform's own test runner and no
dependencies. The viewer bundle, its manifest and the acceptance suite arrive together with the snapshot projector.
