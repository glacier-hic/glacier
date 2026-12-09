# Building and Publishing the Dev Container Images

Two Docker images are maintained in this repo, on the GitHub Container Registry
(`ghcr.io/<owner>/glacier-dev`; js-contrib's up to v1.9 are `jhputschke/xscape-fno4d-dev` on
Docker Hub):

| Image tag | Dockerfile | Target hardware |
|---|---|---|
| `glacier-dev:cu126` | `Dockerfile.dev` | GH200, H100, A100, RTX 20/30/40xx (sm_75–sm_90) |
| `glacier-dev:cu132` | `Dockerfile.dev.blackwell` | All of the above + GB200, GB10 (sm_100) |

---

## Option A — GitHub Actions (recommended)

The workflow file `.github/workflows/docker-dev.yml` builds and pushes both images. Four jobs run in parallel on native runners (no QEMU emulation), then a merge step combines the per-arch images into a single multi-arch manifest.

```
build (cu126-amd64) ─┐
build (cu126-arm64) ─┼─→ merge → ghcr.io/<owner>/glacier-dev:cu126
build (cu132-amd64) ─┤
build (cu132-arm64) ─┴─→ merge → ghcr.io/<owner>/glacier-dev:cu132
```

### When does it run?

Only when started by hand: **Actions → Build & push dev images → Run workflow**, or
`gh workflow run docker-dev.yml`. (js-contrib's workflow also ran on a push to `main` that
changed a Dockerfile; GLACIER's does not, so a merge never publishes an image by itself.)

### One-time setup

None for the push: the workflow uses its own `GITHUB_TOKEN` (`packages: write`). A new package
is private: make `glacier-dev` public once in the package's settings. Docker Hub secrets
(`DOCKERHUB_USERNAME` / `DOCKERHUB_TOKEN`), when the repository has them, only lift the
anonymous pull limit for the `nvidia/cuda` base images. The workflow file must be on `main`
for the **Run workflow** button to appear.

### Runner types

| Runner | Arch | Cost |
|---|---|---|
| `ubuntu-latest` | `linux/amd64` — native | Free tier |
| `ubuntu-24.04-arm` | `linux/arm64` — native | Billed at 2× minute rate |

Using native runners avoids QEMU emulation, which would otherwise extend arm64 build time from ~45 min to 2–3 hours for an image this size.

---

## Option B — Local build on macOS (single arch, no push)

Building a CUDA image locally does **not** require a GPU. `nvcc` is never invoked during `docker build`; the CUDA toolkit is only used at container runtime.

```bash
cd glacier/tools

# GH200 / cu126
docker build -t glacier-dev:cu126 -f Dockerfile.dev .

# Blackwell / cu132
docker build -t glacier-dev:cu132 -f Dockerfile.dev.blackwell .
```

This produces a single-arch image matching the host (arm64 on Apple Silicon, amd64 on Intel Mac). Suitable for local testing; not suitable for distribution to both arch types.

---

## Option C — Local multi-arch build with buildx (slow on Mac)

```bash
# One-time: create a multi-arch builder
docker buildx create --use --name multiarch-builder

# Build and push both arches in one command
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t ghcr.io/yourname/glacier-dev:cu126 \
  -f Dockerfile.dev \
  --push .
```

> **Warning:** On Apple Silicon, `linux/amd64` runs under QEMU emulation and will take 2–3 hours for this image. Use GitHub Actions (Option A) for multi-arch production builds.

---

## Pulling the image

Once pushed, `docker pull` automatically selects the correct arch:

```bash
docker pull ghcr.io/glacier-hic/glacier-dev:cu126   # GH200 / standard CUDA
docker pull ghcr.io/glacier-hic/glacier-dev:cu132   # Blackwell
```
