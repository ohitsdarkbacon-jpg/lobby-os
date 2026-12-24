#!/bin/bash
# Runs while the test disk is made. Adds what a pretend PC needs to use itself.
set -euxo pipefail

# The account is made at the first start, the way an installer does it, so it gets the same files a real one gets.
# The password only protects a computer that exists for a few minutes and that nobody can reach.
cat > /usr/lib/systemd/system/lobby-test-player.service <<'EOF'
[Unit]
Description=Make the pretend player
Before=systemd-user-sessions.service display-manager.service plasmalogin.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/bash -c 'id gamer || { useradd --create-home gamer; usermod -aG wheel gamer; echo gamer:gamer | chpasswd; }'
[Install]
WantedBy=multi-user.target
EOF

cat > /usr/lib/systemd/system/lobby-test-agent.service <<'EOF'
[Unit]
Description=Answer the test
[Service]
ExecStart=/usr/bin/python3 /usr/lib/lobby-test/agent.py
Restart=always
RestartSec=1
[Install]
WantedBy=multi-user.target
EOF
systemctl enable lobby-test-player.service lobby-test-agent.service

# Log in without a password screen
for name in plasmalogin sddm; do
    mkdir -p "/etc/$name.conf.d"
    printf '[Autologin]\nUser=gamer\nSession=plasma.desktop\n' > "/etc/$name.conf.d/90-lobby-test.conf"
done

install -m 0644 /usr/lib/lobby-test/pretend-game.desktop /usr/share/applications/pretend-game.desktop

# Start-up messages also go to a file outside the pretend PC, for when it gets stuck early
mkdir -p /usr/lib/bootc/kargs.d
echo 'kargs = ["console=ttyS0", "console=tty0"]' > /usr/lib/bootc/kargs.d/90-lobby-test.toml
