# GLACIER

**Pre-release, under construction.** Nothing here is released or supported yet; use
[js-contrib](https://github.com/glacier-hic/glacier-contrib) for productions.

GLACIER (GPU-accelerated Liquefier And Coupled In-medium Energy-loss Routines) is a
distribution layer on top of [X-SCAPE](https://github.com/JETSCAPE/X-SCAPE): it pins a tested
combination of components in one manifest, `glacier.lock.toml`, and builds them with GPU
support (CUDA, Metal).

## Fetch and build

```bash
conda activate js_fno                     # the build environment (on the GB10)
tools/glacier fetch                       # every component at its pinned commit, plus data
tools/glacier status                      # checkouts against the manifest
tools/glacier verify-data                 # data against data/checksums.toml
tools/glacier build --preset cuda         # X-SCAPE with the production flags
```

The components land in `external/xscape`, laid out as X-SCAPE's `get_*.sh` scripts lay them
out, so the production drivers work unchanged.

## Reference

The first release must reproduce, byte for byte, the output of js-contrib v1.9 (8fa020e) with
js-analysis v1.9 (86a8b54) on X-SCAPE contrib a5992989. Its reference results are the gate run
`final1` on each machine (`results/ref_v19`, levels 0–2 and A): it ran the same code (the tags
add only documentation), and matched the earlier reference, js-contrib's `glacier-transition`
(1d59d50), except v1.9's listed output changes (the beams of two-stage HepMC3 files).
`tools/build_reference.sh` builds a reference tree the way js-contrib users do, for the comparison.

## License

GPL-3.0-or-later, as X-SCAPE.
