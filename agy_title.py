"""Antigravity's title command: it reads the state of the session on stdin and prints it the way Codex titles its terminal."""
import json
import sys

state = json.load(sys.stdin)
word = {"idle": "Ready", "initializing": "Initializing"}.get(state.get("agent_state"), "Working")
print("Action required" if state.get("tool_confirmation_pending") else word, "|", state.get("conversation_id") or "")
