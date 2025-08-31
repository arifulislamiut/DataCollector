#!/bin/bash

# Industrial Desktop Auto-start Removal Script
# Removes desktop autostart and related files for Host Controller

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUTOSTART_DIR="$HOME/.config/autostart"
DESKTOP_FILE="$AUTOSTART_DIR/host-controller.desktop"
DESKTOP_SCRIPT="$SCRIPT_DIR/start_host_controller_desktop.sh"
WATCHDOG_SCRIPT="$HOME/host_controller_watchdog.sh"
PID_FILE="$HOME/host_controller.pid"

# Remove desktop entry
if [ -f "$DESKTOP_FILE" ]; then
    rm "$DESKTOP_FILE"
    echo -e "${GREEN}✓${NC} Removed desktop autostart entry: $DESKTOP_FILE"
else
    echo -e "${YELLOW}Desktop autostart entry not found: $DESKTOP_FILE${NC}"
fi

# Remove desktop startup script
if [ -f "$DESKTOP_SCRIPT" ]; then
    rm "$DESKTOP_SCRIPT"
    echo -e "${GREEN}✓${NC} Removed desktop startup script: $DESKTOP_SCRIPT"
else
    echo -e "${YELLOW}Desktop startup script not found: $DESKTOP_SCRIPT${NC}"
fi

# Kill Host Controller process if running
if pgrep -f "host_controller.py" > /dev/null; then
    pkill -f host_controller.py
    echo -e "${GREEN}✓${NC} Stopped Host Controller process"
fi

# Kill watchdog process if running
if pgrep -f host_controller_watchdog.sh > /dev/null; then
    pkill -f host_controller_watchdog.sh
    echo -e "${GREEN}✓${NC} Stopped watchdog process"
fi

# Remove watchdog script
if [ -f "$WATCHDOG_SCRIPT" ]; then
    rm "$WATCHDOG_SCRIPT"
    echo -e "${GREEN}✓${NC} Removed watchdog script: $WATCHDOG_SCRIPT"
fi

# Remove PID file
if [ -f "$PID_FILE" ]; then
    rm "$PID_FILE"
    echo -e "${GREEN}✓${NC} Removed PID file: $PID_FILE"
fi

# Optionally re-enable systemd service if it exists
if systemctl list-unit-files | grep -q '^host-controller.service'; then
    echo -e "${YELLOW}You may want to re-enable the systemd service if needed:${NC}"
    echo "  sudo systemctl enable host-controller"
    echo "  sudo systemctl start host-controller"
fi

echo -e "${GREEN}Desktop autostart removal complete!${NC}"
