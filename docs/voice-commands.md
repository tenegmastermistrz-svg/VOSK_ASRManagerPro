# Voice Command Definition Guide

Welcome to the guide for creating custom voice commands for the VOSK ASR Manager Pro. This document will walk you through the new declarative system for defining, managing, and troubleshooting your own commands.

## 1. The Basics: The `voice_cmds.json` File

The entire voice command system is now driven by a single, user-friendly JSON file located at `conf/voice_cmds.json`. This allows you to add or change powerful functionality without touching any Python code.

The process follows a simple **"Trigger-Action"** model, defined in the JSON:

-   **Trigger:** A specific phrase you speak (e.g., `"open the calculator"`).
-   **Action:** A declarative object that describes *what* the application should do.

> **Fuzzy Matching:** The recognition engine uses "fuzzy matching." This means you don't have to say the trigger phrase perfectly. As long as the recognized text is about 80% similar to a trigger, the command will execute.

## 2. How to Add a New Command

Adding a new command is as simple as adding a new object to the `commands` array in `conf/voice_cmds.json`.

#### Step 1: Open the JSON File
Locate and open `conf/voice_cmds.json` in a text or code editor.

#### Step 2: Add a New Command Object
Let's add a command to type a greeting. Add the following JSON object to the `commands` array. Remember to add a comma after the preceding `}` if it's not the last item.

```json
{
  "trigger": "say hello",
  "description": "Types a friendly greeting.",
  "action": {
    "type": "TYPE_TEXT",
    "params": { "text": "Hello from VOSK! " }
  }
}
```

#### Step 3: Save and Restart
Save the `voice_cmds.json` file and restart the main VOSK ASR Manager Pro application. Your new command is now active!

### Deconstructing the Command
-   `"trigger"`: The phrase the system listens for.
-   `"description"`: A brief explanation of what the command does (for your reference).
-   `"action"`: An object describing the action.
    -   `"type"`: The category of action to perform.
    -   `"params"`: A dictionary of parameters needed for that action type.

## 3. Guide to Action Types

Here are the different action `type` values you can use and the `params` they require.

### `LAUNCH_APP`
Opens a system application.
-   **`app_name`**: The name of the application. Currently supports `"calculator"` and `"notepad"`.

*Example:*
```json
"action": { "type": "LAUNCH_APP", "params": { "app_name": "calculator" } }
```

### `TYPE_TEXT`
Simulates typing a specific string of text.
-   **`text`**: The string to type.

*Example:*
```json
"action": { "type": "TYPE_TEXT", "params": { "text": "This is my boilerplate text. " } }
```

### `KEY_PRESS`
Simulates pressing and releasing a single key.
-   **`key`**: The name of the key (e.g., `"enter"`, `"tab"`, `"a"`). Special keys are named according to the `pynput` library (e.g., `ctrl`, `shift`, `alt`, `cmd`, `f1`, etc.).

*Example:*
```json
"action": { "type": "KEY_PRESS", "params": { "key": "enter" } }
```

### `KEY_COMBO`
Simulates a keyboard shortcut (hotkey).
-   **`keys`**: A list of key names to be pressed together. Modifier keys (`ctrl`, `alt`, `shift`, `cmd`) should come first.

*Example:*
```json
"action": { "type": "KEY_COMBO", "params": { "keys": ["ctrl", "s"] } }
```

### `EXECUTE_SHELL` (Advanced & Security Note)
Executes a shell script.
-   **`script_name`**: The name of the script file.
-   **SECURITY**: For your safety, this action can **only** run scripts located inside the `scripts/` folder in the application directory. You can place your own `.sh` (on Linux/macOS) or `.bat` (on Windows) files in this folder to create complex custom commands safely.

*Example (assuming `scripts/my_backup.sh` exists):*
```json
"action": { "type": "EXECUTE_SHELL", "params": { "script_name": "my_backup.sh" } }
```

### `SET_TRANSLATION_LANG`
Changes the target language for the Live Translation extension.
-   **`lang_code`**: The two-letter code for the language (e.g., `"es"`, `"fr"`, `"de"`).

*Example:*
```json
"action": { "type": "SET_TRANSLATION_LANG", "params": { "lang_code": "fr" } }
```

### `SET_COMMANDS_ACTIVE`
Enables or disables the entire voice command system.
-   **`active`**: `true` to enable, `false` to disable.

*Example:*
```json
"action": { "type": "SET_COMMANDS_ACTIVE", "params": { "active": false } }
```

## 4. Troubleshooting
-   **Command Not Working?** Check the console window for error messages. Common issues are malformed JSON (e.g., a missing comma) or an incorrect `type` or `param` name.
-   **Always Restart:** The `voice_cmds.json` file is only read when the application starts. You must restart the program after any changes.
