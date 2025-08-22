# -*- coding: utf-8 -*-
"""
Voice Command Definitions for VOSK ASR Manager Pro Extensions.

This module loads declarative command definitions from a JSON file and uses a
handler-based system to map them to their corresponding Python actions.
"""

import json
import sys
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Dict, Callable, Any

# Import optional dependencies for command actions.
try:
    from pynput.keyboard import Controller, Key
except ImportError:
    Controller = Key = None

if TYPE_CHECKING:
    from vosk_extensions import VoskExtensionManager

# --- Action Handler Functions ---

def _handle_launch_app(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles launching safe, predefined applications."""
    app_name = params.get("app_name")
    if not app_name or not manager.system_automation:
        return
    # The execute_command method in SystemAutomation already contains the
    # cross-platform logic and safety checks. We can reuse it.
    manager.system_automation.execute_command(f"open {app_name}")

def _handle_key_combo(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles pressing a combination of keys (hotkey)."""
    if not Controller or not Key: return
    keys_to_press = params.get("keys", [])
    if not keys_to_press: return

    keyboard = Controller()
    try:
        key_objects = [Key[k] if k in Key.__members__ else k for k in keys_to_press]

        modifiers = [k for k in key_objects if isinstance(k, Key)]
        regular_keys = [k for k in key_objects if not isinstance(k, Key)]

        # Determine the final key to be pressed
        if regular_keys:
            final_key = regular_keys[0]
            # Ensure the final key is not also in the modifiers list if it's a special char
            modifiers = [m for m in modifiers if m != final_key]
        elif modifiers:
            # Handle case of only special keys, e.g. ctrl+alt+delete
            final_key = modifiers.pop()
        else:
            return # Nothing to press

        # Press modifiers
        for mod in modifiers:
            keyboard.press(mod)

        # Press and release the final key
        keyboard.press(final_key)
        keyboard.release(final_key)

        # Release modifiers in reverse order
        for mod in reversed(modifiers):
            keyboard.release(mod)
    except Exception as e:
        print(f"ERROR: Failed to execute key combo {keys_to_press}: {e}")

def _handle_key_press(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles pressing a single key."""
    if not Controller or not Key: return
    key_name = params.get("key")
    if not key_name: return

    try:
        key_to_press = Key[key_name] if key_name in Key.__members__ else key_name
        Controller().press(key_to_press)
        Controller().release(key_to_press)
    except Exception as e:
        print(f"WARNING: Invalid key '{key_name}' for KEY_PRESS action: {e}")

def _handle_type_text(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles typing a specific string of text."""
    if not Controller: return
    text_to_type = params.get("text", "")
    if text_to_type:
        Controller().type(text_to_type)

def _handle_execute_shell(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles executing a shell script from a sandboxed directory."""
    script_name = params.get("script_name")
    if not script_name: return

    # --- SECURITY CHECK ---
    # We construct the path to the script and ensure it is located within
    # the 'scripts' subdirectory of the application's root folder.
    app_root = Path(__file__).parent
    scripts_dir = app_root / "scripts"
    script_path = (scripts_dir / script_name).resolve()

    if scripts_dir not in script_path.parents:
        print(f"SECURITY WARNING: Attempt to execute script outside of sandboxed 'scripts' directory denied: {script_name}")
        return

    if not script_path.exists():
        print(f"WARNING: Script not found for EXECUTE_SHELL action: {script_path}")
        return

    print(f"INFO: Executing safe script: {script_path}")
    try:
        if sys.platform == "win32" and (script_name.endswith(".bat") or script_name.endswith(".cmd")):
             subprocess.Popen([str(script_path)])
        elif script_name.endswith(".sh"):
             subprocess.Popen(["sh", str(script_path)])
        else:
             # For other executable types, we might need more specific handling
             # but this is a reasonable default for cross-platform executables.
             subprocess.Popen([str(script_path)])
    except Exception as e:
        print(f"ERROR: Failed to execute script {script_name}: {e}")


def _handle_set_translation_lang(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles changing the target language for translation."""
    if not manager.translator: return
    lang_code = params.get("lang_code")
    if lang_code:
        setattr(manager.translator, 'target_language', lang_code)

def _handle_set_commands_active(params: Dict[str, Any], manager: 'VoskExtensionManager'):
    """Handles enabling or disabling the voice command engine."""
    if not manager.voice_commands: return
    is_active = params.get("active", False)
    setattr(manager.voice_commands, 'active', is_active)


def register_all_commands(manager: 'VoskExtensionManager'):
    """
    Registers all voice commands by loading them from a declarative JSON file
    and mapping them to their corresponding action handlers.
    """
    if not manager.voice_commands:
        print("WARNING: Voice Command Engine not available. Skipping command registration.")
        return

    ACTION_TYPE_MAP: Dict[str, Callable] = {
        "LAUNCH_APP": _handle_launch_app,
        "KEY_COMBO": _handle_key_combo,
        "KEY_PRESS": _handle_key_press,
        "TYPE_TEXT": _handle_type_text,
        "EXECUTE_SHELL": _handle_execute_shell,
        "SET_TRANSLATION_LANG": _handle_set_translation_lang,
        "SET_COMMANDS_ACTIVE": _handle_set_commands_active,
    }

    config_path = Path(__file__).parent / "conf" / "voice_cmds.json"
    if not config_path.exists():
        print(f"WARNING: Voice command configuration not found at {config_path}")
        return

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)

        for command in config.get("commands", []):
            trigger = command.get("trigger")
            action_obj = command.get("action")

            if not trigger or not isinstance(action_obj, dict):
                print(f"WARNING: Skipping invalid command entry in JSON: {command}")
                continue

            action_type = action_obj.get("type")
            params = action_obj.get("params", {})
            handler_func = ACTION_TYPE_MAP.get(action_type)

            if handler_func:
                final_action = lambda text, p=params, h=handler_func: h(p, manager)
                manager.voice_commands.register_command(trigger, final_action)
            else:
                print(f"WARNING: No handler found for action type '{action_type}'.")

    except (json.JSONDecodeError, IOError) as e:
        print(f"ERROR: Failed to load or parse voice command configuration: {e}")
