#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Installs the MCP server on Linux, as the service xtreme-mcp, or this version over an older one:
#   sudo ./install.sh             then write the console's address and password in /etc/xtreme360/mcp.conf
#   sudo ./install.sh --remove    takes it out, and leaves /etc/xtreme360
set -euo pipefail
cd "$(dirname "$0")"
SERVICE=xtreme-mcp PROGRAM=xtreme360_mcp.py CONFIG=/etc/xtreme360/mcp.conf
FILES=/usr/local/lib/xtreme360 UNIT=/etc/systemd/system/$SERVICE.service
die() { echo "$1" >&2; exit 1; }

[ "$EUID" = 0 ] || die "Run it with sudo: sudo ./install.sh"
if [ "${1:-}" = --remove ]; then
	systemctl disable --now "$SERVICE" 2>/dev/null || true
	rm -f "$UNIT" "$FILES/$PROGRAM"
	rmdir "$FILES" 2>/dev/null || true
	systemctl daemon-reload
	echo "Removed. $CONFIG is still there."
	exit
fi
OWNER=${SUDO_USER:-root}
[ "$OWNER" != root ] || die "Run it with sudo from your own account, not as root."
/usr/bin/python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "It needs Python 3.10 or later, in /usr/bin/python3."

install -d "$FILES" /etc/xtreme360
install -m 644 "$PROGRAM" "$FILES/"
# It has the console's password, so it's nobody else's to read. One that's there stays.
if [ ! -f "$CONFIG" ]; then
	# Its commands come with this home's own addresses, to be copied as they are.
	DEVICE=$(ip -4 route show default 2>/dev/null | sed -n '1s/.* dev \([^ ]*\).*/\1/p') || true
	ROUTE=$(ip -4 route show dev "${DEVICE:-none}" scope link 2>/dev/null | grep -m 1 '/.* src ') || true
	NETWORK=${ROUTE%% *} ADDRESS=$(sed -n 's/.* src \([0-9.]*\).*/\1/p' <<< "$ROUTE")
	install -m 600 -o "$OWNER" /dev/null "$CONFIG"
	sed "s#@NETWORK@#${NETWORK:-192.168.0.0/24}#; s#@ADDRESS@#${ADDRESS:-192.168.0.10}#g" linux/mcp.conf > "$CONFIG"
fi
sed "s/@USER@/$OWNER/" linux/$SERVICE.service > "$UNIT"
systemctl daemon-reload
systemctl enable "$SERVICE"
systemctl restart "$SERVICE"
sleep 2
journalctl -u "$SERVICE" -n 3 --no-pager -o cat
systemctl is-active --quiet "$SERVICE" || die "It didn't start: journalctl -u $SERVICE"
echo "Settings / Ajustes: $CONFIG"
