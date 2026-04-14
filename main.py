#!/usr/bin/env python3
"""lil-agents — animated AI companion characters for the Linux desktop."""
import argparse
import json
import sys


def probe():
    """Print taskbar geometry and compositing status, then exit."""
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gtk, Gdk  # noqa: F401 — needed to init display

    from lil_agents.taskbar_geometry import get_taskbar_geometry, is_compositing_active
    from lil_agents.shell_env import resolve_shell_env, find_binary

    geo = get_taskbar_geometry()
    compositing = is_compositing_active()
    shell_env = resolve_shell_env()
    claude_path = find_binary("claude", shell_env)
    gemini_path = find_binary("gemini", shell_env)

    result = {
        "taskbar": {
            "x": geo.taskbar_x,
            "width": geo.taskbar_width,
            "top_y": geo.taskbar_top_y,
            "height": geo.taskbar_height,
        },
        "compositing": compositing,
        "binaries": {
            "claude": claude_path,
            "gemini": gemini_path,
        },
    }
    print(json.dumps(result, indent=2))
    if not compositing:
        print(
            "\nWARNING: No compositor detected. Transparent windows are not supported.\n"
            "Characters will run in degraded (opaque) mode.\n"
            "Enable a compositor (GNOME/Mutter is recommended) for the full experience.",
            file=sys.stderr,
        )
    return 0


def main():
    parser = argparse.ArgumentParser(description="lil-agents desktop companion")
    parser.add_argument("--probe", action="store_true",
                        help="Print taskbar geometry and exit (diagnostic mode)")
    args = parser.parse_args()

    if args.probe:
        sys.exit(probe())

    # Full application launch
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")

    from lil_agents.app import LilAgentsApp
    app = LilAgentsApp()
    sys.exit(app.run(sys.argv))


if __name__ == "__main__":
    main()
