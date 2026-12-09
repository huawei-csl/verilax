#!/usr/bin/env bash
#
# Route one XSTop block's detailed route on the SLURM cluster, and bring the
# routed ODB home (TODO #120n, D-0011). With FROM=synth, the block's whole
# chain runs there instead: synth -> floorplan -> place -> CTS -> global route
# -> detailed route + fill cells, and every result comes home.
#
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> check    # preflight: payload, tools, remote queue
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> stage    # rsync the payload + tool tree to the cluster
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> smoke    # minutes: rootfs (minted once), memory cap, binary, read_db
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> submit   # sbatch the route; job id -> build/pnr/.offload-<Block>-jobid
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> status   # squeue + sacct + done markers + log tails
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> fetch    # logs + reports always; 5_2_route.odb if it exists
#   designs/xiangshan/hw/pnr/offload-route.sh <Block> cancel   # scancel the submitted job
#
#   <Block> XSTop is the top assembled over the blocks (pnr/XSTop/config.mk,
#   #120o): FROM=synth, and the payload carries each block's LEF and _typ.lib
#   (_tc.lib and _bc.lib for a block hardened under CORNERS, D-0013).
#
#   Env: MEM_GB=256  CPUS=32  TIME=3-00:00:00  PART=<cluster.env SLURM_OFFLOAD_PARTITION>
#        NODE=<pin one node>  EXCLUDE=<cluster.env SLURM_DOCKER_EXCLUDE>  DRY=1  RESUME=1
#        BASE=ubuntu:noble-20250925 (the image's base: a dated tag of our own, see below)
#        ROOTFS_BASE=<cluster.env SLURM_OFFLOAD_ROOTFS_BASE> (where the minted userland lives)
#        FROM=grt    (default) ship 5_1_grt.odb and run 5_2_route only
#        FROM=synth  ship the RTL and run the whole chain to 5_route.odb there
#        FINISH=1    also the finish (fill, final report, abstract) there; the GDS stays local
#        ORFS_VARS="SKIP_INCREMENTAL_REPAIR=1 ..."  ORFS variables for every make in the job
#
# WHY FROM=synth. A 500 ps target (D-0012) means every block is re-hardened
# from synth, and the chain up to global route is itself too heavy for this
# host beside its peers: MemBlock's took 8.0 h at a 53.5 GiB peak (global
# route 42.6 GiB at 1.70 M cells), so Backend's, at ~3.3 M cells, would not
# fit the 91 GiB host at all. On the cluster the whole chain runs under one
# cap, and only the finish (fill, final report, abstract, GDS) runs here.
#
# WHY THIS EXISTS. A block of XSTop runs synth -> floorplan -> place -> CTS ->
# global route on this host (hw/pnr/harden.sh, every stage of Frontend under
# 24 GiB), and then its detailed route does not: Frontend's was killed at a
# 40 GiB cap and again at 64 GiB, still in its first iteration, at 0.95 M cells
# (TODO #120n). Route memory follows the cell count at roughly 70 GB per
# million cells on this design, as on cva6-ara. The user chose (2026-10-12) to
# run the block routes on the cluster's 1 TB nodes rather than cut XSTop into
# ~25 blocks that fit under 40 GiB. So: the chain up to `5_1_grt.odb` runs
# here as before, `5_2_route` runs there, and everything after it (fill, final
# report, the abstract) runs here again on the fetched ODB, through harden.sh.
#
# HOW IT RUNS THERE. The OpenROAD this repository uses (hdl/scripts/local.env,
# OPENROAD_EXE) is a from-source build against a newer glibc than the cluster
# nodes have, so it cannot run on them directly. The sibling project that owns
# that build runs it on the cluster inside a rootless Docker container of the
# matching Ubuntu release, with the tool tree bind-mounted at the SAME absolute
# path it has here, because the binary's RUNPATH is absolute. This script
# followed that precedent until the 500 ps chains of 2026-10-16: rootless
# docker's store is node-local under /tmp, something empties it (all of it,
# not by age), and three multi-day chains on a 1.5 TB node died between
# stages when every python3 in the running container lost its stdlib.
#
# So docker now only MINTS the userland, once: the image is built on a node
# that has a daemon, exported, and unpacked as a plain directory tree on the
# cluster's shared storage (ROOTFS_BASE, which nothing sweeps), keyed by the
# Dockerfile's hash. A job enters it with `unshare -rm` + bind mounts +
# `chroot` (enter.sh): no daemon, no node-local store, any node with user
# namespaces. The job's own SLURM cgroup is the memory cap (`--mem`; the
# smoke proves it kills, with no swap), and a 5 s sampler of that cgroup
# records the peak, because the nodes' kernel has no memory.peak. The run's
# exit code and peak are what this script exists to bring back; D-0011 is
# sized from them.
#
# WHAT GOES THERE. Three trees, each rsync'd relative to its root and mounted
# in the chroot at the path it has here:
#   the design payload  (this repository's root -> the same path in the container):
#       the block's pnr/<Block>/{config.mk,constraint.sdc}, build/syn/views (the
#       fakeram LEF/LIB the block instantiates), the ORFS objects dir, and the
#       five result files detailed route reads (5_1_grt.odb/.sdc, route.guide,
#       updated_clks.sdc, clock_period.txt);
#   the ORFS flow       (toolchains/openroad/flow: Makefile, settings.mk, scripts,
#       util, platforms/asap7), from wherever hdl/scripts/toolchains.sh resolves it;
#   the tool tree       (hw/openroad/{tools/install,dependencies} of the sibling
#       project, ~1.2 GB, mounted read-only), seeded by hard link from a tree
#       already on the cluster when cluster.env names one (SLURM_OFFLOAD_TOOLS_SEED).
#
# This script names no host: the SLURM head node, the remote base directory,
# the rootfs directory, the partitions and the nodes without a docker daemon
# (which cannot mint) all come from
# scripts/slurm/cluster.env, which is untracked (see cluster.env.example).
#
# Nothing heavy runs locally here: stage/fetch are rsyncs, SLURM is the referee.
{   # Parsed whole before it runs (TODO #113a): an edit saved mid-run cannot splice in.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESIGN_DIR="$(cd "$HERE/../.." && pwd)"
REPO_DIR="$(cd "$DESIGN_DIR/../.." && pwd)"

say()  { printf '\033[36m[offload]\033[0m %s\n' "$*"; }
fail() { printf '\033[31m[offload] error:\033[0m %s\n' "$*" >&2; exit 2; }
run()  { if [ "$DRY" = 1 ]; then printf 'DRY: %s\n' "$*"; else eval "$@"; fi; }
usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

BLOCK="${1:-}"; CMD="${2:-}"
[ -n "$BLOCK" ] && [ -n "$CMD" ] || { usage; exit 2; }
case "$BLOCK" in -h|--help) usage; exit 0 ;; esac

# --- the cluster, from cluster.env (untracked; names the host) -----------------
CLUSTER_ENV="$REPO_DIR/scripts/slurm/cluster.env"
[ -f "$CLUSTER_ENV" ] || fail "no $CLUSTER_ENV -- copy cluster.env.example and fill it in"
# shellcheck disable=SC1090
. "$CLUSTER_ENV"
[ -n "${SLURM_HOST:-}" ] && [ -n "${SLURM_DIR:-}" ] || fail "cluster.env sets no SLURM_HOST / SLURM_DIR"
REMOTE="$SLURM_HOST"
REMOTE_BASE="${SLURM_OFFLOAD_BASE:-$(dirname "$SLURM_DIR")/verilax-offload}"
REMOTE_ROOT="$REMOTE_BASE/$BLOCK/root"
REMOTE_JOB="$REMOTE_BASE/$BLOCK/job"
REMOTE_TOOLS="$REMOTE_BASE/tools/root"
TOOLS_SEED="${SLURM_OFFLOAD_TOOLS_SEED:-}"
# FROM is remembered per block at submit, so status and fetch need not repeat it.
FROM_FILE="$DESIGN_DIR/build/pnr/.offload-$BLOCK-from"
FROM="${FROM:-$(cat "$FROM_FILE" 2>/dev/null || echo grt)}"
ORFS_VARS="${ORFS_VARS:-}"
case "$ORFS_VARS" in *"'"*) echo "ORFS_VARS may not contain a single quote" >&2; exit 2 ;; esac

MEM_GB="${MEM_GB:-256}"
CPUS="${CPUS:-32}"
TIME="${TIME:-3-00:00:00}"
PART="${PART:-${SLURM_OFFLOAD_PARTITION:-${SLURM_PARTITION:-}}}"
[ -n "$PART" ] || fail "no partition: set PART= or SLURM_OFFLOAD_PARTITION in cluster.env"
NODE="${NODE-}"
EXCLUDE="${EXCLUDE-${SLURM_DOCKER_EXCLUDE:-}}"
DRY="${DRY:-0}"
RESUME="${RESUME:-0}"
IMAGE="${IMAGE:-verilax-orfs:24.04}"
# The base is a DATED noble tag, not `ubuntu:24.04`, on purpose. Image layers
# are content-addressed and shared across every image on a node, and the
# sibling project's image is built FROM ubuntu:24.04: while one of its
# containers runs, that layer cannot be freed, so once the nightly sweep has
# hollowed it (see heal-store.sh) no purge-and-pull can heal it -- the
# 2026-10-13 smokes on the first node saw exactly that. A layer no other image
# shares is always ours to purge and re-pull. Same release, same glibc.
BASE="${BASE:-ubuntu:noble-20250925}"

# The userland: the Ubuntu release the binary was built on, plus exactly the
# shared libraries `ldd openroad` resolves to outside the tool tree, and what
# ORFS's flow.sh shells out to. python3-yaml is load-bearing and its absence
# is silent: without it ORFS exports none of variables.yaml's defaults and
# dies on the first one it reads. Preflighted in-chroot. Two stages, and the
# second is `FROM scratch`: the image is ONE layer of its own, sharing no
# snapshot with whatever base layer the sweep has hollowed (the sibling
# project's fix, verified on a 1.5 TB node on 2026-10-13).
dockerfile_text() {
    printf 'FROM %s AS build\n' "$BASE"
    cat <<'DOCKER'
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      libqt5charts5 libqt5widgets5t64 libqt5gui5t64 libqt5core5t64 \
      libopengl0 libgl1 libglvnd0 libglx0 \
      libgomp1 libyaml-cpp0.8 libbz2-1.0 libreadline8t64 libtinfo6 \
      libtcl8.6 tcl-tclreadline \
      libicu74 libpcre2-16-0 libpcre2-8-0 libpng16-16t64 libfreetype6 \
      libharfbuzz0b libgraphite2-3 libdouble-conversion3 libmd4c0 \
      libbrotli1 libbsd0 libmd0 libzstd1 libx11-6 libxau6 libxcb1 libxdmcp6 \
      make bash coreutils time python3 python3-yaml \
    && rm -rf /var/lib/apt/lists/*
FROM scratch
COPY --from=build / /
ENV PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
DOCKER
}
# The minted tree is named by the Dockerfile's hash: a changed package list
# mints a new tree beside the old one, and a running job's tree never changes.
# The user's rule for the cluster: what must outlive a job lives on shared
# storage (nothing there is deleted automatically), never in a node's /tmp.
ROOTFS_BASE="${ROOTFS_BASE:-${SLURM_OFFLOAD_ROOTFS_BASE:-$(dirname "$SLURM_DIR")/tmp/verilax-rootfs}}"
ROOTFS="$ROOTFS_BASE/orfs-noble-$(dockerfile_text | sha256sum | cut -c1-12)"

# --- the tools, from local.env / toolchains.sh ---------------------------------
[ -f "$REPO_DIR/hdl/scripts/local.env" ] && . "$REPO_DIR/hdl/scripts/local.env"
. "$REPO_DIR/hdl/scripts/toolchains.sh"
[ -x "${OPENROAD_EXE:-}" ] || fail "OPENROAD_EXE=${OPENROAD_EXE:-} is not executable"
[ -f "$ORFS_DIR/Makefile" ]  || fail "ORFS_DIR=$ORFS_DIR has no Makefile"
# The binary's RUNPATH is absolute and points inside its own project tree, so
# that tree is mounted in the container at the path it has here. The project
# root is whatever precedes hw/openroad/ in OPENROAD_EXE.
case "$OPENROAD_EXE" in
    */hw/openroad/*) TOOLS_MOUNT="${OPENROAD_EXE%%/hw/openroad/*}" ;;
    *) fail "OPENROAD_EXE=$OPENROAD_EXE is not under a <project>/hw/openroad/ tree; this script mounts that tree" ;;
esac
OR_REL="${OPENROAD_EXE#"$TOOLS_MOUNT"/}"
YOSYS_REL=""
case "${YOSYS_EXE:-}" in "$TOOLS_MOUNT"/*) YOSYS_REL="${YOSYS_EXE#"$TOOLS_MOUNT"/}" ;; esac
CONTAINER_ROOT="$REPO_DIR"

# --- the block --------------------------------------------------------------------
CONFIG_REL="designs/xiangshan/pnr/$BLOCK/config.mk"
[ -f "$REPO_DIR/$CONFIG_REL" ] || fail "no $CONFIG_REL -- a block is routed from its own config.mk"
NICK="xiangshan_$BLOCK"
VARIANT="base"
# XSTop is the top assembled over the blocks (pnr/XSTop/config.mk, #120o): it is
# the design itself, so its nickname is the top's, and it ships the five block
# abstracts its XS_BLOCKS list names instead of a constraint file of its own.
# Its FLOW_VARIANT is its config's, not base: base under the top's nickname is
# the flat run's, which the fetch below would otherwise move aside (#144e).
TOP_BLOCKS=""
if [ "$BLOCK" = XSTop ]; then
    NICK="xiangshan"
    TOP_BLOCKS="$(sed -n 's/^XS_BLOCKS *= *//p' "$REPO_DIR/$CONFIG_REL")"
    [ -n "$TOP_BLOCKS" ] || fail "$CONFIG_REL names no XS_BLOCKS"
    VARIANT="$(sed -n 's/^export FLOW_VARIANT *= *//p' "$REPO_DIR/$CONFIG_REL")"
    [ -n "$VARIANT" ] && [ "$VARIANT" != base ] \
        || fail "$CONFIG_REL sets no FLOW_VARIANT of its own; under base it would overwrite the flat run's results"
fi
WORK_REL="designs/xiangshan/build/pnr"
RES_REL="$WORK_REL/results/asap7/$NICK/$VARIANT"
LOG_REL="$WORK_REL/logs/asap7/$NICK/$VARIANT"
REP_REL="$WORK_REL/reports/asap7/$NICK/$VARIANT"
OBJ_REL="$WORK_REL/objects/asap7/$NICK/$VARIANT"
case "$FROM" in
    grt)   SHIP="5_1_grt.odb 5_1_grt.sdc route.guide updated_clks.sdc clock_period.txt"
           GOALS="do-5_2_route" ;;
    # Plain targets, one per stage, so each gets its own done marker and its
    # own sampled peak; make's own dependencies chain them in the fresh tree.
    synth) SHIP=""
           GOALS="synth floorplan place cts grt route" ;;
    *)     fail "FROM=$FROM: want grt or synth" ;;
esac
# FINISH=1 runs the finish there too: fill, final report (~33 GiB on Frontend)
# and the abstract, so this host is left only the GDS (KLayout is not in the
# userland; harden.sh --to do-klayout_tech,do-klayout,do-gds-merged,do-gds).
# With RESUME=1 on a finished chain, only these run.
FINISH="${FINISH:-0}"
if [ "$FINISH" = 1 ]; then
    GOALS="$GOALS do-finish"
    [ "$BLOCK" = XSTop ] || GOALS="$GOALS do-generate_abstract"
fi
[ "$FROM" = grt ] || [ -n "$YOSYS_REL" ] || fail "FROM=synth needs YOSYS_EXE under $TOOLS_MOUNT (it is ${YOSYS_EXE:-unset})"
JOBID_FILE="$DESIGN_DIR/build/pnr/.offload-$BLOCK-jobid"
TSV="$DESIGN_DIR/build/pnr/harden-$BLOCK.tsv"
LOCAL_JOBDIR="$DESIGN_DIR/build/pnr/offload-$BLOCK"

# ssh with the quoting that survives: the whole remote command is single-quoted
# once, so no command below may contain a single quote of its own.
rsh() { ssh -o BatchMode=yes "$REMOTE" bash -lc "'$*'"; }

design_payload() {
    if [ -n "$TOP_BLOCKS" ]; then
        # The top: its parent config and SDC, and every block's abstract.
        printf '%s\n' designs/xiangshan/pnr/config.mk designs/xiangshan/pnr/constraint.sdc
        local b
        for b in $TOP_BLOCKS; do
            # A block hardened under CORNERS (D-0013) has a timing model per corner;
            # one hardened before it has the single _typ.lib.
            local r="$WORK_REL/results/asap7/xiangshan_$b/base"
            printf '%s\n' "$r/$b.lef"
            if [ -f "$REPO_DIR/$r/${b}_tc.lib" ]; then
                printf '%s\n' "$r/${b}_tc.lib" "$r/${b}_bc.lib"
            else
                printf '%s\n' "$r/${b}_typ.lib"
            fi
        done
    else
        printf '%s\n' "designs/xiangshan/pnr/$BLOCK/constraint.sdc"
    fi
    printf '%s\n' "$CONFIG_REL" \
        "designs/xiangshan/build/syn/views"
    # A block's own step hooks (PRE_GLOBAL_ROUTE_TCL and the like) beside its config.
    local f
    for f in "$REPO_DIR/designs/xiangshan/pnr/$BLOCK"/*.tcl; do
        [ -f "$f" ] && printf '%s\n' "${f#"$REPO_DIR"/}"
    done
    [ "$FROM" = synth ] || printf '%s\n' "$OBJ_REL"
    for f in xstop.files.f xstop.defines.f xstop.incdirs.f; do
        [ -f "$REPO_DIR/designs/xiangshan/build/syn/$f" ] && printf '%s\n' "designs/xiangshan/build/syn/$f"
    done
    # The RTL itself, when synth runs there: every source the list names that
    # lives in this repository (absolute paths, mounted at the same path).
    if [ "$FROM" = synth ]; then
        local l
        while read -r l; do
            case "$l" in "$REPO_DIR"/*) printf '%s\n' "${l#"$REPO_DIR"/}" ;; esac
        done < "$REPO_DIR/designs/xiangshan/build/syn/xstop.files.f"
    fi
    for f in $SHIP; do printf '%s\n' "$RES_REL/$f"; done
}
# platforms/common holds the generic Verilog synth techmaps (lcu_kogge_stone.v);
# a route alone never read it, synth does.
orfs_payload()  { printf '%s\n' Makefile settings.mk scripts util platforms/asap7 platforms/common; }
tools_payload() { printf '%s\n' hw/openroad/tools/install hw/openroad/dependencies; }

# Symlinks in the tool tree that resolve outside it arrive dangling on the
# cluster and fail as a bare exit 127; they are re-sent dereferenced.
escaping_symlinks() {
    ( cd "$TOOLS_MOUNT" || return
      tools_payload | while read -r d; do find "$d" -type l -print 2>/dev/null; done \
      | while read -r l; do
            t="$(readlink -f "$l" 2>/dev/null || true)"
            case "$t" in "$TOOLS_MOUNT"/*) ;; *) printf '%s\n' "$l" ;; esac
        done )
}

# --- the job files ------------------------------------------------------------------
# Written into the staging tree, so a queued job is a self-contained snapshot
# that an edit to this script cannot reach.
write_job_files() {
    local d="$1"
    mkdir -p "$d"

    dockerfile_text >"$d/Dockerfile"

    # Minting needs a sound store for the few minutes it builds. The
    # node-local rootless-docker image store is swept (docker's
    # root is under /tmp), and the sweep can be partial: layer RECORDS survive
    # without their content, so the base image cannot exec a shell, or a build
    # reports every layer CACHED and the container has no /usr/bin/python3
    # (the 2026-10-13 smokes on the first node). Docker's own cache is purged
    # and the base re-pulled; when the pull refuses on a leftover empty layerdb
    # record, that is rmdir'd. Only docker's cache under its root dir is
    # touched, nothing of ours. Two lessons from those smokes: the daemon is a
    # lingering user service that may not be up in the first seconds of a step,
    # and "cannot run" then is NOT "hollow" (the first smoke on a large-memory node
    # purged a sound store on that misreading); and a layer a RUNNING container
    # pins survives every purge, which is why the base is a tag of our own.
    cat >"$d/heal-store.sh" <<HEAL
#!/usr/bin/env bash
# exit 0: store sound (or healed); 3: no daemon / not healable -- exclude this node
set -uo pipefail
up=0
for i in \$(seq 1 12); do docker info >/dev/null 2>&1 && { up=1; break; }; sleep 5; done
[ \$up -eq 1 ] || { echo "=== \$(date '+%F %T')  no rootless docker on \$(hostname) after 60 s: exclude this node (SLURM_DOCKER_EXCLUDE)"; exit 3; }
hollow() { docker image inspect "\$1" >/dev/null 2>&1 && ! docker run --rm "\$1" /bin/sh -c "test -x /bin/ls" >/dev/null 2>&1; }
if hollow $BASE || hollow $IMAGE; then
  echo "=== \$(date '+%F %T')  image store is hollow on \$(hostname): purging docker's cache, re-pulling $BASE"
  docker container prune -f >/dev/null 2>&1 || true     # a stopped/created container pins its image
  docker rmi -f $BASE $IMAGE >/dev/null 2>&1 || true
  docker image prune -f >/dev/null 2>&1 || true
  docker builder prune -a -f >/dev/null 2>&1 || true
  if ! docker pull $BASE; then
    echo "=== \$(date '+%F %T')  pull refused: removing EMPTY layerdb records, retrying"
    r=\$(docker info -f "{{.DockerRootDir}}")
    find "\$r/image/overlay2/layerdb/sha256" -mindepth 1 -maxdepth 1 -type d -empty -print -exec rmdir {} + || true
    docker pull $BASE
  fi
  if hollow $BASE; then
    echo "=== \$(date '+%F %T')  $BASE is STILL hollow after the re-pull on \$(hostname): its layer is pinned (a running container?); exclude this node"
    docker ps --format "    running: {{.ID}} {{.Image}} {{.Status}}"
    exit 3
  fi
  echo "=== \$(date '+%F %T')  store healed on \$(hostname)"
else
  echo "=== \$(date '+%F %T')  image store on \$(hostname) is sound"
fi
HEAL
    chmod +x "$d/heal-store.sh"

    # The mint: build the image, export it, unpack it on shared storage. Once
    # per Dockerfile hash; concurrent smokes serialise on a mkdir lock, and a
    # tree is only ever renamed into place whole, with .minted written last.
    cat >"$d/mint-rootfs.sh" <<MINT
#!/usr/bin/env bash
# exit 0: rootfs present (or minted); 3: this node cannot mint
set -uo pipefail
R=$ROOTFS
[ -e \$R/.minted ] && { echo "=== rootfs \$R present (minted \$(cat \$R/.minted))"; exit 0; }
mkdir -p \$(dirname \$R)
for i in \$(seq 1 60); do mkdir \$R.lock 2>/dev/null && break; [ -e \$R/.minted ] && exit 0; sleep 30; done
[ -d \$R.lock ] || { echo "=== \$R.lock held for 30 min: a dead mint? rmdir it"; exit 3; }
trap 'rmdir \$R.lock' EXIT
[ -e \$R/.minted ] && exit 0
echo "=== \$(date '+%F %T')  minting \$R on \$(hostname): heal the store, docker build $IMAGE"
bash $REMOTE_JOB/heal-store.sh || exit 3
docker build -t $IMAGE -f $REMOTE_JOB/Dockerfile $REMOTE_JOB 2>&1 | tail -5
if ! docker run --rm $IMAGE /usr/bin/python3 -c "import yaml" >/dev/null 2>&1; then
  echo "=== built image is HOLLOW (no python3): one rebuild with --no-cache"
  docker build --no-cache -t $IMAGE -f $REMOTE_JOB/Dockerfile $REMOTE_JOB 2>&1 | tail -5
  docker run --rm $IMAGE /usr/bin/python3 -c "import yaml" >/dev/null 2>&1 || { echo "=== built image is STILL hollow"; exit 3; }
fi
c=\$(docker create $IMAGE /bin/true) || exit 3
rm -rf \$R.part; mkdir -p \$R.part
# Not as root: owners are not kept, and device nodes are bind-mounted from the
# host. usr/bin/X11 is a symlink to '.', which the shared storage refuses.
docker export \$c | tar -x -C \$R.part --no-same-owner --exclude='dev/*' --exclude=usr/bin/X11
docker rm \$c >/dev/null
[ -x \$R.part/usr/bin/python3 ] && [ -x \$R.part/usr/bin/make ] || { echo "=== export incomplete in \$R.part"; exit 3; }
cp $REMOTE_JOB/Dockerfile \$R.part/.Dockerfile
echo "\$(date '+%F %T') on \$(hostname)" > \$R.part/.minted
mv \$R.part \$R
echo "=== \$(date '+%F %T')  minted \$R (\$(du -sh \$R | cut -f1))"
MINT
    chmod +x "$d/mint-rootfs.sh"

    # The entry: run under `unshare -rm` (a user + mount namespace, root only
    # inside it), it mounts the minted tree read-only, binds the host's
    # /proc /sys /dev, a job-private /tmp and the three payload trees at the
    # paths they have here, and chroots. Nothing in it lives in a node's /tmp.
    cat >"$d/enter.sh" <<ENTER
#!/usr/bin/env bash
set -euo pipefail
R=$ROOTFS
[ -e \$R/.minted ] || { echo "ERROR: no minted rootfs at \$R (the smoke mints it)" >&2; exit 3; }
mkdir -p \$R$CONTAINER_ROOT \$R$TOOLS_MOUNT \$R/job $REMOTE_JOB/tmp
mount --rbind \$R \$R; mount -o remount,bind,ro \$R
for m in proc sys dev; do mount --rbind /\$m \$R/\$m; done
mount --bind $REMOTE_JOB/tmp \$R/tmp
mount --bind $REMOTE_JOB \$R/job
mount --bind $REMOTE_ROOT \$R$CONTAINER_ROOT
mount --bind $REMOTE_TOOLS \$R$TOOLS_MOUNT; mount -o remount,bind,ro \$R$TOOLS_MOUNT
exec chroot \$R /usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \\
  HOME=/tmp/home TERM=dumb QT_QPA_PLATFORM=offscreen OFFLOAD_JOB_ID=\${OFFLOAD_JOB_ID:-} \\
  SMOKE_ODB=\${SMOKE_ODB:-} "\$@"
ENTER
    chmod +x "$d/enter.sh"

    local ys="/bin/false"
    [ -n "$YOSYS_REL" ] && ys="$TOOLS_MOUNT/$YOSYS_REL"
    cat >"$d/in-container.sh" <<CONTAINER
#!/usr/bin/env bash
# Runs INSIDE the chroot (enter.sh): the goals, one ORFS stage each, with done
# markers (a requeued job resumes at the interrupted stage) and a 5 s memory
# sampler of the job's SLURM cgroup, which is the cap (the node kernel has no
# memory.peak; quote peaks as SAMPLED).
set -euo pipefail
ROOT=$CONTAINER_ROOT
ORFS=\$ROOT/toolchains/openroad/flow
CFG=\$ROOT/$CONFIG_REL
WORK=\$ROOT/$WORK_REL
OR=$TOOLS_MOUNT/$OR_REL
export HOME=/tmp/home
mkdir -p \$HOME /job/done
JOB=\${OFFLOAD_JOB_ID:-nojob}
START=\$(date '+%Y%m%d-%H%M%S')
MEMCSV=/job/mem-\$JOB-\$START.csv
STAGEF=/job/.stage-\$JOB
CG=\$(cut -d: -f3 /proc/self/cgroup); CG=/sys/fs/cgroup\${CG%%/step_*}

echo "=== \$(date '+%F %T')  openroad -version  (\$OR)"
\$OR -version
n=\$(python3 \$ORFS/scripts/defaults.py 2>/dev/null | wc -l)
echo "=== ORFS defaults exported: \$n"
[ "\$n" -gt 50 ] || { echo "ERROR: defaults.py yielded \$n lines -- pyyaml missing?" >&2; exit 4; }

echo "elapsed_s,goal,mem_current_gib" > "\$MEMCSV"
echo "=== memory.max in the job cgroup: \$(cat \$CG/memory.max 2>/dev/null || echo unreadable)  trace: \$MEMCSV"
( t0=\$(date +%s)
  while :; do
    c=\$(cat \$CG/memory.current 2>/dev/null || echo 0)
    s=\$(cat "\$STAGEF" 2>/dev/null || echo -)
    printf '%d,%s,%.3f\n' \$(( \$(date +%s) - t0 )) "\$s" "\$(awk -v b="\$c" 'BEGIN{printf "%.3f", b/1073741824}')" >> "\$MEMCSV"
    sleep 5
  done ) &
SAMPLER=\$!
trap 'kill \$SAMPLER 2>/dev/null || true' EXIT

rc=0
for g in $GOALS; do
  if [ -e "/job/done/\$g" ]; then
    echo "=== \$(date '+%F %T')  \$g  SKIPPED (done marker from \$(cat /job/done/\$g))"
    continue
  fi
  echo "\$g" > "\$STAGEF"
  echo "=== \$(date '+%F %T')  \$g  (NUM_CORES=$CPUS${ORFS_VARS:+  $ORFS_VARS})"
  g0=\$(date +%s)
  DISPLAY= QT_QPA_PLATFORM=offscreen \\
  make -C "\$ORFS" DESIGN_CONFIG="\$CFG" WORK_HOME="\$WORK" \\
    OPENROAD_EXE="\$OR" YOSYS_EXE="$ys" KLAYOUT_CMD=/bin/false \\
    ISSUE_VARIABLES= NUM_CORES=$CPUS $ORFS_VARS "\$g" || rc=\$?
  pk=\$(awk -F, -v s="\$g" '\$2==s && \$3>m {m=\$3} END {printf "%.2f", m+0}' "\$MEMCSV")
  echo "=== \$(date '+%F %T')  \$g rc=\$rc  wall \$(( \$(date +%s) - g0 )) s  sampled peak \$pk GiB (5 s cadence)"
  [ "\$rc" = 0 ] || break
  echo "job \$JOB \$(date '+%F %T')" > "/job/done/\$g"
done
echo "=== memory.events: \$(tr '\n' ' ' < \$CG/memory.events 2>/dev/null || echo unreadable)"
ls -la "\$ROOT/$RES_REL/" || true
tail -5 "\$ROOT/$LOG_REL/5_2_route.log" 2>/dev/null || true
exit \$rc
CONTAINER
    chmod +x "$d/in-container.sh"

    # The smoke: everything that can fail in seconds instead of hours. The
    # rootfs is minted (or found), the chroot enters, the RUNPATH resolves in
    # the bind mount, and the shipped ODB reads back. `smoke.sh probe` is the
    # cap leg, run in a step of its own under 512M: allocate 1 GB and expect
    # rc 137 from SLURM's cgroup. Exits non-zero when any leg failed.
    cat >"$d/smoke.sh" <<SMOKE
#!/usr/bin/env bash
set -uo pipefail
ENTER="unshare -rm --propagation private bash $REMOTE_JOB/enter.sh"
if [ "\${1:-}" = probe ]; then
  echo "=== memory-cap enforcement probe in a 512M step (expect rc 137)"
  \$ENTER python3 -c "b=bytearray(); [b.extend(bytearray(50*1024*1024)) for _ in range(20)]; print('NOT CAPPED')"
  probe_rc=\$?
  echo "=== probe rc=\$probe_rc  (137 = cap enforced; 0 = CAP IGNORED, do not trust --mem)"
  [ "\$probe_rc" = 137 ] && echo "SMOKE PASS: cap" || echo "SMOKE FAIL: memory cap NOT enforced (probe rc=\$probe_rc, want 137)"
  [ "\$probe_rc" = 137 ]; exit
fi
echo "=== \$(date '+%F %T')  node=\$(hostname)  rootfs $ROOTFS"
bash $REMOTE_JOB/mint-rootfs.sh
mint_rc=\$?
echo "=== mint rc=\$mint_rc"
echo "=== the chroot: python3 + yaml, make"
\$ENTER bash -c 'python3 -c "import yaml" && make --version | head -1 && grep PRETTY /etc/os-release'
enter_rc=\$?
echo "=== openroad -version"
\$ENTER $TOOLS_MOUNT/$OR_REL -version
ver_rc=\$?
if [ "$FROM" = synth ]; then
echo "=== yosys -V, and the slang frontend loads"
\$ENTER $TOOLS_MOUNT/$YOSYS_REL -q -m slang -p "help read_slang" >/dev/null
smoke_rc=\$?
else
echo "=== read_db 5_1_grt.odb"
cat >$REMOTE_JOB/smoke.tcl <<'TCL'
read_db \$::env(SMOKE_ODB)
set b [ord::get_db_block]
puts "SMOKE insts=[llength [\$b getInsts]] nets=[llength [\$b getNets]]"
set d [\$b getDieArea]
puts "SMOKE die=[\$d dx]x[\$d dy] dbu"
TCL
SMOKE_ODB=$CONTAINER_ROOT/$RES_REL/5_1_grt.odb \$ENTER $TOOLS_MOUNT/$OR_REL -no_init -exit /job/smoke.tcl
smoke_rc=\$?
fi
echo "=== smoke rc=\$smoke_rc"
fail=0
[ "\$mint_rc" = 0 ]    || { echo "SMOKE FAIL: rootfs mint rc=\$mint_rc"; fail=1; }
[ "\$enter_rc" = 0 ]   || { echo "SMOKE FAIL: chroot entry rc=\$enter_rc"; fail=1; }
[ "\$ver_rc" = 0 ]     || { echo "SMOKE FAIL: openroad -version rc=\$ver_rc"; fail=1; }
[ "\$smoke_rc" = 0 ]   || { echo "SMOKE FAIL: $( [ "$FROM" = synth ] && echo yosys+slang || echo read_db ) rc=\$smoke_rc"; fail=1; }
[ "\$fail" = 0 ] && echo "SMOKE PASS: rootfs + chroot + binary + $( [ "$FROM" = synth ] && echo yosys+slang || echo read_db ) all OK"
exit \$fail
SMOKE
    chmod +x "$d/smoke.sh"

    cat >"$d/route.sbatch" <<SBATCH
#!/usr/bin/env bash
#SBATCH --job-name=xs-$BLOCK-$( [ "$FROM" = synth ] && echo chain || echo route )
#SBATCH --partition=$PART
#SBATCH --mem=${MEM_GB}G
#SBATCH --cpus-per-task=$CPUS
#SBATCH --time=$TIME
#SBATCH --output=$REMOTE_JOB/route-%j.out
#SBATCH --error=$REMOTE_JOB/route-%j.out
#SBATCH --open-mode=append
$( if [ -n "$NODE" ]; then echo "#SBATCH --nodelist=$NODE"; elif [ -n "$EXCLUDE" ]; then echo "#SBATCH --exclude=$EXCLUDE"; fi )
set -euo pipefail
echo "=== \$(date '+%F %T')  node=\$(hostname) job=\$SLURM_JOB_ID restarts=\${SLURM_RESTART_COUNT:-0}"
echo "=== block=$BLOCK from=$FROM goals=$GOALS mem=${MEM_GB}G cpus=$CPUS  (the job's cgroup is the cap)"
echo "=== rootfs $ROOTFS"
free -g | head -2

# The rootfs is minted by the smoke; a job never builds it (no docker here).
[ -e $ROOTFS/.minted ] || { echo "ERROR: no minted rootfs at $ROOTFS: run '<Block> smoke' first" >&2; exit 3; }

echo "=== \$(date '+%F %T')  chroot"
rc=0
OFFLOAD_JOB_ID=\$SLURM_JOB_ID unshare -rm --propagation private \\
  bash $REMOTE_JOB/enter.sh /job/in-container.sh || rc=\$?
echo "=== \$(date '+%F %T')  chroot rc=\$rc"
free -g | head -2
exit \$rc
SBATCH
}

push_job_files() {
    local jd; jd="$(mktemp -d)"; write_job_files "$jd"
    run "rsync -a '$jd/' '$REMOTE:$REMOTE_JOB/'"
    rm -rf "$jd"
}

where_clause() {
    if [ -n "$NODE" ]; then printf -- '--nodelist %s' "$NODE"
    elif [ -n "$EXCLUDE" ]; then printf -- '--exclude %s' "$EXCLUDE"; fi
}

# --- commands -----------------------------------------------------------------------
cmd_check() {
    say "block    $BLOCK  ($CONFIG_REL)"
    say "goals    $GOALS   mem ${MEM_GB}G  cpus $CPUS  time $TIME  partition $PART${NODE:+  node $NODE}${EXCLUDE:+  exclude $EXCLUDE}"
    say "tools    $TOOLS_MOUNT  (openroad: $OR_REL${YOSYS_REL:+, yosys: $YOSYS_REL})"
    say "orfs     $ORFS_DIR"
    say "remote   $REMOTE:$REMOTE_BASE  ($BLOCK/root, $BLOCK/job, tools/root${TOOLS_SEED:+; seed $TOOLS_SEED})"
    local missing=0 p
    while read -r p; do
        [ -e "$REPO_DIR/$p" ] || { echo "  MISSING $p"; missing=1; }
    done < <(design_payload)
    while read -r p; do
        [ -e "$ORFS_DIR/$p" ] || { echo "  MISSING orfs $p"; missing=1; }
    done < <(orfs_payload)
    while read -r p; do
        [ -e "$TOOLS_MOUNT/$p" ] || { echo "  MISSING tools $p"; missing=1; }
    done < <(tools_payload)
    # The bc corner's macro views (D-0013): the configs stop make without them, so a
    # job shipped without them would fail at its first make, on the cluster.
    python3 "$REPO_DIR/designs/xiangshan/hw/syn/derate-views-ff.py" \
        "$REPO_DIR/designs/xiangshan/build/syn" --check \
        || fail "no FF macro views -- run designs/xiangshan/hw/syn/derate-views-ff.py designs/xiangshan/build/syn"
    if [ "$FROM" = synth ]; then
        [ "$missing" -eq 0 ] || fail "payload incomplete -- the top's source set (hw/syn/gen-sources.sh) and fakeram views must exist"
        say "from synth: $(grep -c . "$REPO_DIR/designs/xiangshan/build/syn/xstop.files.f") source file(s), goals $GOALS"
    else
        [ "$missing" -eq 0 ] || fail "payload incomplete -- run the block to global route first (hw/pnr/harden.sh $BLOCK --to 5_1_grt), or FROM=synth"
        local odb="$REPO_DIR/$RES_REL/5_1_grt.odb"
        printf '  5_1_grt.odb  %s B  %s\n' "$(stat -c%s "$odb")" "$(date -r "$odb" '+%F %T')"
    fi
    say "payload size (design / orfs / tools)"
    ( cd "$REPO_DIR"    && design_payload | tr '\n' '\0' | du -shc --files0-from=- 2>/dev/null | tail -1 )
    ( cd "$ORFS_DIR"    && orfs_payload   | tr '\n' '\0' | du -shc --files0-from=- 2>/dev/null | tail -1 )
    ( cd "$TOOLS_MOUNT" && tools_payload  | tr '\n' '\0' | du -shc --files0-from=- 2>/dev/null | tail -1 )
    say "tool-tree symlinks that escape it (staged dereferenced)"
    escaping_symlinks | while read -r p; do printf '  %s -> %s\n' "$p" "$(readlink "$TOOLS_MOUNT/$p")"; done
    say "remote"
    rsh "hostname; df -h $(dirname "$REMOTE_BASE") | tail -1; sinfo -p $PART -o %P,%N,%m,%c,%t,%e | head -12"
    say "queue on $PART"
    rsh "squeue -p $PART --noheader --format=%i,%u,%j,%T,%M,%m,%R | head -10"
}

cmd_stage() {
    say "staging to $REMOTE:$REMOTE_ROOT"
    rsh "mkdir -p $REMOTE_ROOT/toolchains/openroad/flow $REMOTE_JOB $REMOTE_TOOLS"
    # The tool tree is seeded by hard link from a tree already on the cluster
    # when cluster.env names one: byte-identical binaries, so the rsync after
    # it moves only what differs, and rsync writes a changed file to a temp
    # name and renames it over the link, so the seed tree is never modified.
    if [ -n "$TOOLS_SEED" ]; then
        rsh "if [ ! -e $REMOTE_TOOLS/hw/openroad ] && [ -d $TOOLS_SEED/hw/openroad/tools ]; then \
                 echo seeding tool tree by hard link from $TOOLS_SEED; mkdir -p $REMOTE_TOOLS/hw/openroad; \
                 cp -al $TOOLS_SEED/hw/openroad/tools $TOOLS_SEED/hw/openroad/dependencies $REMOTE_TOOLS/hw/openroad/; \
             else echo seed: not needed; fi" || true
    fi
    # One rsync per entry, with the /./ marker and --relative, so each path is
    # recreated under its remote root. Not --files-from: it turns recursion off.
    local p
    while read -r p; do
        say "  design  $p"
        run "rsync -a --relative --info=progress2 '$REPO_DIR/./$p' '$REMOTE:$REMOTE_ROOT/'"
    done < <(design_payload)
    while read -r p; do
        say "  orfs    $p"
        run "rsync -a --relative --info=progress2 '$ORFS_DIR/./$p' '$REMOTE:$REMOTE_ROOT/toolchains/openroad/flow/'"
    done < <(orfs_payload)
    while read -r p; do
        say "  tools   $p"
        run "rsync -a --relative --info=progress2 '$TOOLS_MOUNT/./$p' '$REMOTE:$REMOTE_TOOLS/'"
    done < <(tools_payload)
    while read -r p; do
        [ -n "$p" ] || continue
        say "  deref   $p -> $(readlink "$TOOLS_MOUNT/$p")"
        run "rsync -aL --relative '$TOOLS_MOUNT/./$p' '$REMOTE:$REMOTE_TOOLS/'"
    done < <(escaping_symlinks)
    push_job_files
    say "staged; job files in $REMOTE_JOB"
}

cmd_smoke() {
    push_job_files
    [ "$DRY" = 1 ] && { say "DRY: would srun $REMOTE_JOB/smoke.sh"; return 0; }
    say "smoke on $PART${NODE:+ ($NODE)}: rootfs mint + chroot + binary + $( [ "$FROM" = synth ] && echo yosys+slang || echo "read_db of 5_1_grt.odb" ), then the cap probe"
    rsh "srun --partition $PART $(where_clause) --ntasks 1 --mem 40G --cpus-per-task 4 --time 40 bash $REMOTE_JOB/smoke.sh" || return
    rsh "srun --partition $PART $(where_clause) --ntasks 1 --mem 512M --cpus-per-task 1 --time 5 bash $REMOTE_JOB/smoke.sh probe"
}

cmd_submit() {
    push_job_files
    if [ "$RESUME" = 1 ]; then
        say "RESUME=1: keeping done markers: $(rsh "ls $REMOTE_JOB/done 2>/dev/null | paste -sd, -")"
    else
        run "rsh 'rm -rf $REMOTE_JOB/done'"      # this job's own stage markers, nothing else
        # A chain from synth starts clean: a result left by an earlier route
        # (another clock, another config) must not satisfy a make target.
        [ "$FROM" = synth ] && run "rsh 'rm -rf $REMOTE_ROOT/$RES_REL $REMOTE_ROOT/$LOG_REL $REMOTE_ROOT/$REP_REL $REMOTE_ROOT/$OBJ_REL'"
    fi
    [ "$DRY" = 1 ] && { say "DRY: would sbatch $REMOTE_JOB/route.sbatch"; return 0; }
    local out; out="$(rsh "sbatch --parsable $REMOTE_JOB/route.sbatch")"
    say "submitted job $out  (block $BLOCK, from $FROM, ${MEM_GB}G, $CPUS cores, $TIME, $PART)"
    mkdir -p "$(dirname "$JOBID_FILE")"
    echo "$out" > "$JOBID_FILE"
    echo "$FROM" > "$FROM_FILE"
    say "job id in $JOBID_FILE; watch with: $0 $BLOCK status"
}

cmd_status() {
    local jid=""; [ -f "$JOBID_FILE" ] && jid="$(cat "$JOBID_FILE")"
    say "queue"
    rsh "squeue -u \$USER -o %.9i,%.24j,%.4t,%.10M,%.6D,%R | head -10"
    [ -n "$jid" ] || { say "no job id recorded for $BLOCK"; return 0; }
    say "job $jid"
    rsh "sacct -j $jid --format=JobID,State,Elapsed,MaxRSS,ReqMem,NodeList,ExitCode -P 2>/dev/null | head -6"
    say "done markers + last memory samples"
    rsh "ls $REMOTE_JOB/done 2>/dev/null | paste -sd, -; \
         f=\$(ls -t $REMOTE_JOB/mem-$jid-*.csv 2>/dev/null | head -1); [ -n \"\$f\" ] && tail -3 \$f; true"
    say "tail $REMOTE_JOB/route-$jid.out, then the router log"
    rsh "tail -20 $REMOTE_JOB/route-$jid.out 2>/dev/null; \
         f=$REMOTE_ROOT/$LOG_REL/5_2_route.log; echo ---- \$f; \
         grep -E \"DRT-0195|DRT-0199|Completing|elapsed time|DRT-0267|memory\" \$f 2>/dev/null | tail -12"
}

cmd_fetch() {
    local jid=""; [ -f "$JOBID_FILE" ] && jid="$(cat "$JOBID_FILE")"
    say "fetching logs and reports, then 5_2_route.odb if it exists"
    # A chain from synth replaces the block's whole local build. What was here
    # (an earlier clock's run, a measured result) is kept beside it, once.
    if [ "$FROM" = synth ] && [ -n "$jid" ] && [ ! -e "$REPO_DIR/$RES_REL/.from-job-$jid" ]; then
        local d
        for d in "$RES_REL" "$LOG_REL" "$REP_REL" "$OBJ_REL"; do
            [ -d "$REPO_DIR/$d" ] && [ -n "$(ls -A "$REPO_DIR/$d")" ] || continue
            run "mv '$REPO_DIR/$d' '$REPO_DIR/$d-pre-$jid'"
            say "kept the previous $d as $d-pre-$jid"
        done
        mkdir -p "$REPO_DIR/$RES_REL"; touch "$REPO_DIR/$RES_REL/.from-job-$jid"
    fi
    mkdir -p "$REPO_DIR/$LOG_REL" "$REPO_DIR/$REP_REL" "$LOCAL_JOBDIR"
    # Logs and reports first and unconditionally: a run that walls or is killed
    # leaves no ODB, and its violation trajectory is then the evidence.
    run "rsync -a --info=progress2 '$REMOTE:$REMOTE_ROOT/$LOG_REL/' '$REPO_DIR/$LOG_REL/'"
    run "rsync -a --info=progress2 '$REMOTE:$REMOTE_ROOT/$REP_REL/' '$REPO_DIR/$REP_REL/'"
    run "rsync -a --include='*.out' --include='*.csv' --include='*.sbatch' --include='*.sh' --exclude='*' '$REMOTE:$REMOTE_JOB/' '$LOCAL_JOBDIR/'"
    if [ "$FROM" = synth ]; then
        # Nothing of this block exists here yet: every result and the objects
        # dir (the block's own LEF/LIB merges) come home, so the local finish
        # (harden.sh --to do-6_1_fill,...) starts from 5_route.odb.
        mkdir -p "$REPO_DIR/$RES_REL" "$REPO_DIR/$OBJ_REL"
        run "rsync -a --info=progress2 '$REMOTE:$REMOTE_ROOT/$RES_REL/' '$REPO_DIR/$RES_REL/'"
        run "rsync -a --info=progress2 '$REMOTE:$REMOTE_ROOT/$OBJ_REL/' '$REPO_DIR/$OBJ_REL/'"
        if [ -f "$REPO_DIR/$RES_REL/6_final.odb" ]; then
            say "6_final.odb and the abstract are home; next, local: hw/pnr/harden.sh $BLOCK --to do-klayout_tech,do-klayout,do-gds-merged,do-gds"
        elif [ -f "$REPO_DIR/$RES_REL/5_route.odb" ]; then
            say "5_route.odb is home; next, local: hw/pnr/harden.sh $BLOCK --to do-6_1_fill,do-6_1_fill.sdc,do-6_final.sdc, then do-6_report, do-generate_abstract, the GDS"
        else
            say "NO 5_route.odb: the chain stopped early. Last results: $(ls "$REPO_DIR/$RES_REL" | grep odb | paste -sd' ')"
        fi
    elif rsh "test -f $REMOTE_ROOT/$RES_REL/5_2_route.odb"; then
        run "rsync -a --info=progress2 '$REMOTE:$REMOTE_ROOT/$RES_REL/5_2_route.odb' '$REPO_DIR/$RES_REL/'"
        say "5_2_route.odb is home: $RES_REL/5_2_route.odb"
        say "next, local: hw/pnr/harden.sh $BLOCK  (make continues from the routed ODB: fill, final, abstract)"
    else
        say "NO 5_2_route.odb on the cluster: the route did not finish. Read the trajectory:"
        say "  grep -E 'DRT-0195|Completing' $LOG_REL/5_2_route.log"
    fi
    # The measurement row, beside harden.sh's local ones: wall from sacct, the
    # exit code and sampled peak from the job log, as the cluster wrote them.
    if [ -n "$jid" ] && [ "$DRY" != 1 ]; then
        local acct started wall node rc peak out
        acct="$(rsh "sacct -j $jid --format=Start,ElapsedRaw,NodeList,State -P -n 2>/dev/null | head -1")" || acct=""
        started="${acct%%|*}"; wall="$(printf '%s' "$acct" | cut -d'|' -f2)"; node="$(printf '%s' "$acct" | cut -d'|' -f3)"
        out="$LOCAL_JOBDIR/route-$jid.out"
        rc="$(grep -oE '(container|chroot) rc=[0-9]*' "$out" 2>/dev/null | tail -1 | cut -d= -f2)"
        peak="$(grep -o 'sampled peak [0-9.]* GiB' "$out" 2>/dev/null | tail -1 | awk '{print $3}')"
        [ -f "$TSV" ] || printf 'started\tblock\ttarget\tcores\tcap\texit\twall_s\tpeak_gib\n' > "$TSV"
        if [ "$FROM" = synth ]; then
            # One row per stage, from the job log's per-goal lines.
            local g grc gw gp
            grep -E '^=== .* rc=[0-9]+  wall [0-9]+ s  sampled peak' "$out" 2>/dev/null \
            | sed -E 's/^=== [0-9-]+ [0-9:]+  ([^ ]+) rc=([0-9]+)  wall ([0-9]+) s  sampled peak ([0-9.]+) GiB.*/\1 \2 \3 \4/' \
            | while read -r g grc gw gp; do
                printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${started:-?}" "$BLOCK" "$g@cluster:${node:-?}(sampled)" \
                    "$CPUS" "${MEM_GB}G" "$grc" "$gw" "$gp" >> "$TSV"
                say "recorded in $TSV: $g on ${node:-?}, exit $grc, $gw s, sampled peak $gp GiB"
              done
        else
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${started:-?}" "$BLOCK" "5_2_route@cluster:${node:-?}(sampled)" \
            "$CPUS" "${MEM_GB}G" "${rc:-?}" "${wall:-?}" "${peak:-?}" >> "$TSV"
        say "recorded in $TSV: job $jid on ${node:-?}, exit ${rc:-?}, ${wall:-?} s, sampled peak ${peak:-?} GiB"
        fi
    fi
}

cmd_cancel() {
    [ -f "$JOBID_FILE" ] || fail "no $JOBID_FILE"
    local jid; jid="$(cat "$JOBID_FILE")"
    run "ssh -o BatchMode=yes $REMOTE scancel $jid"
    say "scancelled $jid"
}

case "$CMD" in
    check)  cmd_check ;;
    stage)  cmd_stage ;;
    smoke)  cmd_smoke ;;
    submit) cmd_submit ;;
    status) cmd_status ;;
    fetch)  cmd_fetch ;;
    cancel) cmd_cancel ;;
    *) usage; exit 2 ;;
esac
}; exit
