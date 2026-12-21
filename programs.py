# Add built-in ROM files here and in pyscript_via.toml.
# Python modules export rom = [byte, byte, ...]; .bin/.rom files contain raw bytes.
# Each image must contain 1–2048 bytes. Entries are (unique ID, filename).
# Example: ("pong", "pong.bin"),
PROGRAMS = [
    ("snake", "snake.py"),
    ("assembled_jsr", "assembled_jsr.py"),
    ("smiley face", "smiley.bin"),
    ("keypad", "keypad.bin"),
    ('echo', 'echo.bin'),
    ('echo2', 'echo2.bin'),
    ('echo3', 'echo3.bin'),
    ('echo4', 'echo4.bin'),
    ('echo5', 'echo5.bin'),
    ('keyboard', 'keyboard.bin'),
    ('text_api', 'text_api.bin'),
    ('text_api2', 'text_api2.bin'),
    ('text_out', 'text_out.bin'),
    ('whistler', 'whistler.bin'),
    ('whistler1', 'whistler1.bin'),
    ('whistler2', 'whistler2.bin'),
    ('whistler3', 'whistler3.bin'),
    ('whistler_diagnostic', 'whistler_diagnostic.bin'),
]

# Display metadata; registry IDs and ROM filenames remain unchanged.
FEATURED = {
    "whistler_diagnostic": "Whistler Diagnostic — Machine-code monitor",
    "snake": "Snake",
    "echo5": "Echo 5 — Terminal",
    "smiley face": "Smiley face",
}
DESCRIPTIONS = {
    "whistler_diagnostic": "Flagship machine-code monitor: interactive hexadecimal memory inspection and editing through the VGA terminal. Use the terminal keyboard and keyboard-mapped character ROM.",
    "snake": "Play Snake on the 8 × 8 LED matrix using the arrow keys or original controller.",
    "echo5": "Interactive VGA terminal with keyboard echo, cursor, line wrapping and scrolling. Use the keyboard-mapped character ROM.",
    "smiley face": "A simple LED matrix display demonstration.",
    "keypad": "Keypad input and binary encoding demonstration.",
    "assembled_jsr": "Subroutine-call test.",
    "text_out": "Early VGA text output test. Select the sequential character ROM.",
}
