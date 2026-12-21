# Add built-in ROM files here and in pyscript_via.toml.
# Python modules export rom = [byte, byte, ...]; .bin/.rom files contain raw bytes.
# Each image must contain 1–2048 bytes. Entries are (unique ID, filename).
# Example: ("pong", "pong.bin"),
PROGRAMS = [
    ("snake", "snake.py"),
    ("assembled_jsr", "assembled_jsr.py"),
    ("smiley face", "smiley.bin"),
    ("keypad", "keypad.bin")
]
