FROM mcr.microsoft.com/devcontainers/base:trixie

# bcachefs-tools build deps (Linux side) + FUSE
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential clang llvm libclang-dev pkg-config git curl \
    libaio-dev libblkid-dev libkeyutils-dev liblz4-dev libsodium-dev \
    liburcu-dev libzstd-dev uuid-dev zlib1g-dev libudev-dev libfuse3-dev \
    systemd-dev python3-docutils fuse3 valgrind \
    # Windows side: cross-compiler + Wine to run .exe tests without a VM
    mingw-w64 wine wine64 \
    # Windows VM (phase 3+): headless QEMU/KVM, UEFI, TPM for Win11
    qemu-system-x86 qemu-utils ovmf swtpm \
    # disk tooling for the real test drive
    util-linux parted gdisk smartmontools hdparm nvme-cli fio \
    zstd ripgrep fd-find \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/backups /home/vscode && chown -R vscode:vscode /home/vscode /opt/backups
USER vscode
