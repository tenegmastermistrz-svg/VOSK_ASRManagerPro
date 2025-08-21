# -*- coding: utf-8 -*-
"""
Voice Command Definitions for VOSK ASR Manager Pro Extensions.

This module centralizes the registration of all voice commands, making it
easy to add, remove, or modify commands without altering the core extension logic.
"""

from typing import TYPE_CHECKING

# Import optional dependencies for command actions.
# pynput is used for consistency with the main application's "Outsource" feature.
try:
    from pynput.keyboard import Controller, Key
except ImportError:
    Controller = None
    Key = None

if TYPE_CHECKING:
    from vosk_extensions import VoskExtensionManager

def register_all_commands(manager: 'VoskExtensionManager'):
    """
    Registers all voice commands with the VoiceCommandEngine.

    Args:
        manager (VoskExtensionManager): The main extension manager instance
                                        which holds all component instances.
    """
    if not manager.voice_commands:
        print("WARNING: Voice Command Engine not available. Skipping command registration.")
        return

    # --- ADD YOUR CUSTOM COMMANDS HERE ---

    # Example: A command to type "Hello World!"
    manager.voice_commands.register_command(
        "say hello",
        lambda text: Controller().type("Hello World! ") if Controller else None
    )

    # --- System Automation Commands ---
    # These commands rely on the SystemAutomation component.
    if manager.system_automation:
        manager.voice_commands.register_command(
            "open calculator",
            lambda text: manager.system_automation.execute_command("open calculator", text)
        )
        manager.voice_commands.register_command(
            "open notepad",
            lambda text: manager.system_automation.execute_command("open notepad", text)
        )
        manager.voice_commands.register_command(
            "copy text",
            # This is a placeholder; you might need to select text first.
            lambda text: manager.system_automation.execute_command("copy text", text)
        )
        manager.voice_commands.register_command(
            "paste clipboard",
            lambda text: manager.system_automation.execute_command("paste text", text)
        )
        manager.voice_commands.register_command(
            "switch window",
            lambda text: manager.system_automation.execute_command("switch window", text)
        )
        manager.voice_commands.register_command(
            "minimize window",
            lambda text: manager.system_automation.execute_command("minimize window", text)
        )
        manager.voice_commands.register_command(
            "maximize window",
            lambda text: manager.system_automation.execute_command("maximize window", text)
        )

    # --- Translation Commands ---
    # These commands rely on the LiveTranslator component.
    if manager.translator:
        manager.voice_commands.register_command(
            "translate to spanish",
            lambda text: setattr(manager.translator, 'target_language', 'es')
        )
        manager.voice_commands.register_command(
            "translate to french",
            lambda text: setattr(manager.translator, 'target_language', 'fr')
        )
        manager.voice_commands.register_command(
            "translate to german",
            lambda text: setattr(manager.translator, 'target_language', 'de')
        )

    # --- Feature Toggle Commands ---
    manager.voice_commands.register_command(
        "enable voice commands",
        lambda text: setattr(manager.voice_commands, 'active', True)
    )
    manager.voice_commands.register_command(
        "disable voice commands",
        lambda text: setattr(manager.voice_commands, 'active', False)
    )

    # --- Conversation Summary Command ---
    if manager.summarizer:
        manager.voice_commands.register_command(
            "generate summary",
            lambda text: manager.get_conversation_summary()
        )
