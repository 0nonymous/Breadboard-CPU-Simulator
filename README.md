<div align="center">

# Simulator MK1
### An 8-bit computer, one microcycle at a time.

**Designed and built by Arjun Raj Singh**

[![Launch simulator](https://img.shields.io/badge/Launch-Simulator-2563eb?style=for-the-badge)](https://0nonymous.github.io/Simulator-MK1/)
[![Portfolio](https://img.shields.io/badge/Personal-Portfolio-475569?style=for-the-badge)](https://0nonymous.github.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

**8-bit data · 16-bit addressing · 48-bit microcode · 250 kHz target**

</div>

---

## From breadboards to the browser

Simulator MK1 is an interactive, microcycle-level model of my original 8-bit microcoded breadboard computer. Instead of treating instructions as atomic operations, it exposes the register transfers, shared buses and control signals that execute them. The same architecture can be explored one clock cycle at a time or used to run programs interactively.

The simulator runs entirely in the browser using Python and PyScript/Pyodide. No application backend is required.

## Explore the computer

| Simulation mode | Program mode |
| :--- | :--- |
| Adjustable 1–60 Hz clock | Targets the original 250 kHz hardware clock |
| Step by microcycle or instruction | Run programs interactively |
| Instantaneous register and peripheral states | Instantaneous CPU states with LED matrix persistence |

The interface exposes the ALU, register values, shared data bus, intermediate and final address buses, indexed address adder, memory viewer and six microcode ROM banks. Active bus drivers and receivers are highlighted as the microcode changes.

## Programs

| Program | Description | ROM |
| :--- | :--- | :--- |
| **Snake** | Play Snake on the 8×8 LED matrix using the arrow keys or original controller. Loaded by default. | `snake.py` |
| **Keypad** | Reads a keypad button and encodes its value in binary; for example, button 2 produces the value 2. | `keypad.bin` (add file; see below) |
| **Smiley face** | Displays a smiley face on the LED matrix. | `smiley.bin` |
| **JSR test** | A simple subroutine-call test program. | `assembled_jsr.py` |

<img src="controller.webp" width="200" alt="Original handmade Snake keypad controller">

*The interactive keypad uses artwork from my original physical controller.*

## Architecture

| Component | Specification |
| :--- | :--- |
| Data bus | 8 bits, shared |
| Address bus | 16 bits, with independent indexed address adder |
| Microcode | 48-bit horizontal control word, six 8-bit ROM banks |
| Program ROM | 2 KiB, write-protected |
| Registers | A, B, X, SP, IR, PC, MAR and flags |
| Peripherals | Two simplified VIA devices, 4×4 keypad, 8×8 yellow LED matrix |
| Hardware clock | 250 kHz |

```mermaid
flowchart TD
    MC[Microcode ROMs 0–5] -. Control signals .-> REG[Registers]
    REG <--> DB[Shared 8-bit data bus]
    REG --> ALU[ALU]
    ALU --> DB
    REG --> AB[Intermediate address bus]
    AB --> ADD[16-bit address adder]
    X[X offset] --> ADD
    ADD --> DEC[Final address bus / decoder]
    DEC --> ROM[Program ROM]
    DEC --> RAM[RAM]
    DEC --> V1[VIA 1]
    DEC --> V2[VIA 2]
    ROM --> DB
    RAM <--> DB
    V1 <--> DB
    V2 <--> DB
    V1 <--> KP[Keypad]
    V2 --> LED[LED matrix]
```

### Memory map

| Address range | Device |
| :--- | :--- |
| `0000–07FF` | Program ROM |
| `0800–FEDF` | RAM |
| `FEE0–FEEF` | VIA 1 — keypad on Port A |
| `FEF0–FEFF` | VIA 2 — matrix columns on A, active-low rows on B |
| `FF00–FFFF` | RAM — stack page |

The VIA model implements ORB, ORA, DDRB and DDRA, mirrored within each 16-byte region. It is not a full 6522 or electrical timing model. Program mode accumulates illuminated matrix pixels between GUI updates to approximate persistence of vision; actual clock speed depends on browser performance.

## Run locally

```bash
git clone https://github.com/0nonymous/Simulator-MK1.git
cd Simulator-MK1
python3 -m http.server 8000
```

Open [localhost:8000](http://localhost:8000). Internet access is needed for the pinned PyScript runtime. Select **Program → Run** to play Snake. Use arrow keys or click and hold keypad buttons.

## Bring your own machine code

Upload a `.py` ROM containing a literal `rom = [0x00, ...]` assignment, or a raw `.bin` / `.rom` file. Images must contain 1–2048 bytes and are zero-padded. Python uploads are parsed as data, not executed. **Download binary** exports the full 2048-byte ROM. Uploaded programs are temporary.

To register a built-in program, place its file in the repository root, add its entry to `PROGRAMS` in `programs.py`, and add the corresponding mapping under `[files]` in `pyscript_via.toml`:

```python
("keypad", "keypad.bin"),
```

```toml
"./keypad.bin" = "./keypad.bin"
```

Reload the page. The keypad ROM is not bundled in this archive; add your original binary before registering it.

## Source layout

| File | Purpose |
| :--- | :--- |
| `engine_via.py` | Microcycle execution and ROM loading |
| `modules_via.py` | Digital hardware and peripheral models |
| `code_old.py` | Microcode definitions |
| `gui_via_static.py` | Browser interface and display updates |
| `programs.py` | Built-in ROM registry |
| `pyscript_via.toml` | Browser filesystem configuration |
| `index.html`, `style.css` | Interface layout and styling |
| `controller.webp` | Original controller artwork |

## License

Released under the [MIT License](LICENSE). External PyScript/Pyodide runtime components are distributed separately under their own license terms.

---

<div align="center">

**Arjun Raj Singh** · [Portfolio](https://0nonymous.github.io/) · [GitHub](https://github.com/0nonymous)

</div>
