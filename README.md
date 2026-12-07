# GLACIER

**Pre-release, under construction.** Nothing here is released or supported yet; use
[js-contrib](https://github.com/jhputschke/js-contrib) for productions.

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

The first release must reproduce, byte for byte, the output of the js-contrib tag
`glacier-transition` (1d59d50) on X-SCAPE contrib a5992989. `tools/build_reference.sh` builds
that reference the way js-contrib users do, for the comparison.

## License

GPL-3.0-or-later, as X-SCAPE.
