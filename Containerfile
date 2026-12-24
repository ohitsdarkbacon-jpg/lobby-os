# Lobby OS = Bazzite (Linux with NVIDIA drivers, Steam and Proton) + the Lobby shell + fps tuning.
# BASE is bazzite-nvidia-open for NVIDIA cards from the GTX 16 and RTX series on, or bazzite for AMD and Intel.
ARG BASE=bazzite-nvidia-open

FROM scratch AS ctx
COPY build_files /
COPY system_files /system_files
COPY tests /tests

FROM ghcr.io/ublue-os/${BASE}:stable

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    bash /ctx/build.sh

RUN bootc container lint
