#!/usr/bin/env python3
"""
quad_split.py — Opens an iTerm2 window with tabs and panels configured via JSON.

Usage:
    python3 quad_split.py config.json

JSON structure:
{
  "profile": "Default",
  "tabs": [
    {
      "profile": "Hotline",
      "layout": {
        "split": "vertical",
        "children": [
          { "split": "horizontal", "children": ["panel1", "panel2"] },
          { "split": "horizontal", "children": ["panel3", "panel4"] }
        ]
      },
      "panels": {
        "panel1": { "dir": "~/Projects", "command": "git status" },
        "panel2": { "dir": "~/Projects", "command": "npm run dev" },
        "panel3": { "dir": "~/Logs",     "command": "tail -f app.log" },
        "panel4": { "dir": "~/" }
      }
    }
  ]
}

Notes:
- "layout" describes the split tree. Leaf nodes are panel names (strings).
- "split": "vertical"   → side by side.
- "split": "horizontal" → top and bottom.
- "profile" per tab overrides the global profile.
- "command" is optional; if omitted only cd to the directory.
- "dir" is optional; if omitted no cd is performed.
"""

import os
import sys
import json
import iterm2


def resolve_profile(tab_cfg: dict, global_profile: str | None) -> str | None:
    return tab_cfg.get("profile", global_profile)


async def send_to_pane(session, panel_cfg: dict):
    if d := panel_cfg.get("dir"):
        expanded = os.path.expanduser(d)
        await session.async_send_text(f"cd {expanded}\n")
    if cmd := panel_cfg.get("command"):
        await session.async_send_text(f"{cmd}\n")


async def build_layout(node, parent_session, panels_cfg: dict, profile: str | None) -> dict:
    """
    Recursively traverses the layout tree.
    Returns a dict {panel_name: session} with all created sessions.
    """
    # Leaf node: panel name
    if isinstance(node, str):
        return {node: parent_session}

    split = node.get("split", "horizontal")
    is_vertical = split == "vertical"
    children = node.get("children", [])
    sessions = {}

    # Create all sibling sessions by always splitting from parent_session
    child_sessions_list = [parent_session]
    for _ in children[1:]:
        new_session = await parent_session.async_split_pane(
            vertical=is_vertical,
            profile=profile,
        )
        child_sessions_list.append(new_session)

    # Recurse into each child with its corresponding session
    for child, child_session in zip(children, child_sessions_list):
        result = await build_layout(child, child_session, panels_cfg, profile)
        sessions.update(result)

    return sessions


async def main(connection):
    try:
        with open(config_path) as f:
            config = json.load(f)
    except FileNotFoundError:
        print(f"Error: file '{config_path}' not found.", file=sys.stderr)
        return
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON: {e}", file=sys.stderr)
        return

    global_profile = config.get("profile")
    tabs_cfg = config.get("tabs", [])

    if not tabs_cfg:
        print("Error: JSON does not contain 'tabs'.", file=sys.stderr)
        return

    app = await iterm2.async_get_app(connection)

    first_tab_profile = resolve_profile(tabs_cfg[0], global_profile)
    window = await iterm2.Window.async_create(connection, profile=first_tab_profile)
    if window is None:
        print("Error: could not create iTerm2 window.", file=sys.stderr)
        return

    for tab_index, tab_cfg in enumerate(tabs_cfg):
        tab_profile = resolve_profile(tab_cfg, global_profile)
        layout = tab_cfg.get("layout")
        panels_cfg = tab_cfg.get("panels", {})

        if not layout:
            print(f"Tab {tab_index + 1}: missing 'layout', skipping.", file=sys.stderr)
            continue

        if tab_index == 0:
            tab = window.current_tab
        else:
            tab = await window.async_create_tab(profile=tab_profile)

        if tab is None:
            print(f"Error: could not create tab {tab_index + 1}.", file=sys.stderr)
            continue

        root_session = tab.current_session
        panel_sessions = await build_layout(layout, root_session, panels_cfg, tab_profile)

        # Send commands to each panel
        for panel_name, session in panel_sessions.items():
            cfg = panels_cfg.get(panel_name, {})
            await send_to_pane(session, cfg)


if len(sys.argv) != 2:
    print("Usage: python3 quad_split.py <config.json>")
    sys.exit(1)

config_path = sys.argv[1]

iterm2.run_until_complete(main)
