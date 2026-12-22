<div align="center">

# Simulator MK1

**Version 2.1.1**
### An 8-bit computer, one microcycle at a time.

**Original computer designed and built by Arjun Raj Singh**


[![Launch simulator](https://img.shields.io/badge/Launch-Simulator-2563eb?style=for-the-badge)](https://0nonymous.github.io/Breadboard-CPU-Simulator/)
[![Portfolio](https://img.shields.io/badge/Personal-Portfolio-475569?style=for-the-badge)](https://0nonymous.github.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)

**8-bit data · 16-bit addressing · 48-bit microcode · 250 kHz target**

</div>

---

## From breadboards to the browser

Simulator MK1 is an interactive, microcycle-level model of my original 8-bit microcoded breadboard computer. Instead of treating instructions as atomic operations, it exposes the register transfers, shared buses and control signals that execute them. The same architecture can be explored one clock cycle at a time or used to run programs interactively.

The simulator runs entirely in the browser using Python and PyScript/Pyodide. No application backend is required.

<img src="PXL_20260217_175246322.jpg" width="720" alt="Original computer hardware photograph">

## Explore the computer

| Workspace | Purpose |
| :--- | :--- |
| Simulation | Adjustable 1–60 Hz clock; microcycle and instruction stepping; instantaneous peripheral states |
| Emulation | Interactive execution targeting 250 kHz; LED matrix persistence |
| Programming | Edit, assemble, import/export source and load machine code directly into ROM |

Emulation mode is selected by default and starts paused. It places the peripherals above the CPU; Simulation mode places them below. Both modes execute the same microcycle-level engine, with no instruction-level shortcuts.

The interface exposes the ALU, register values, shared data bus, intermediate and final address buses, indexed address adder, memory viewer and six microcode ROM banks. Active bus drivers and receivers are highlighted as the microcode changes.

## Programs

18 original ROM programs are included. Featured programs appear first in the selector, with a short description below the controls. Snake remains the default ROM.

| Featured program | Description |
| :--- | :--- |
| **Whistler Diagnostic** | Flagship machine-code monitor. Accepts hexadecimal input through the terminal for memory inspection and editing. Demonstrates interactive operation beyond fixed ROM applications. Use the keyboard-mapped character ROM. |
| **Snake** | Interactive game on the 8×8 LED matrix. Use arrow keys or the original controller. |
| **Echo 5** | VGA terminal with keyboard echo, cursor, line wrapping and scrolling. Use the keyboard-mapped character ROM. |
| **Smiley face** | Basic LED matrix display demonstration. |

The remaining original development ROMs are preserved: `whistler`, `whistler1`, `whistler2`, `whistler3`, `echo`, `echo2`, `echo3`, `echo4`, `keyboard`, `text_api`, `text_api2`, `text_out`, `keypad`, and `assembled_jsr`. The keypad program demonstrates binary encoding of key presses; the JSR program tests subroutine calls. Select the sequential character ROM for `text_out`.

The bundled binary program images are 2 KiB. Repeated copies in the original ROM exports were removed without changing the underlying program bytes. Whistler command syntax and execution-transfer behavior are not documented here because they have not been fully verified in the simulator.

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
| Peripherals | Two simplified VIA devices, 4×4 keypad, 16×4 terminal keyboard, 8×8 yellow LED matrix, VGA character display |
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
    V1 <--> KB[Terminal keyboard]
    RAM --> VGA[VGA character display]
    V1 --> VGA
    V2 --> LED[LED matrix]
```

### Memory map

| Address range | Device |
| :--- | :--- |
| `0000–07FF` | Program ROM |
| `0800–FEDF` | RAM |
| `FEE0–FEEF` | VIA 1 — keypad and VGA scroll on Port A; terminal keyboard on Port B |
| `FEF0–FEFF` | VIA 2 — matrix columns on A, active-low rows on B |
| `FF00–FFFF` | RAM — stack page |

The VIA model implements ORB, ORA, DDRB and DDRA, mirrored within each 16-byte region. It is not a full 6522 or electrical timing model. Emulation mode accumulates illuminated matrix pixels between GUI updates to approximate persistence of vision; actual clock speed depends on browser performance.

## VGA character display

Red-orange 8×8 glyphs on a dark blue background, using the bundled corrected 2048-byte keyboard character ROM (`chargen.bin`). The 25×16 visible characters use shared CPU RAM FC00–FDFF with a 32-byte row stride. VIA 1 Port A, bits 3:0, supplies a circular row offset. Rendering occurs at GUI refresh, not CPU clock speed. The existing 4×4 keypad remains unchanged; the terminal keyboard is connected to VIA 1 Port B.

Choose **Original — Sequential** for older programs (e.g. `text_out`) or **New — Keyboard mapped** for newer terminal programs. If text looks incorrect, switch ROMs. Both use fixed LSB-left pixel order and eight consecutive bytes per character; switching fonts does not alter RAM or reset the CPU. The original 2040-byte ROM is padded with eight zero bytes for character FF.

### Terminal keyboard

Four 4×4 membrane-style keypads, with active-high returns on PB4–PB7 and binary scan select on PB0–PB3. Space is 0x17, Enter is 0x89. Click and hold or type on the host keyboard. Unlabelled buttons are clickable and return their physical matrix scan codes. Emulation mode starts paused with peripherals above the CPU; Simulation mode places them below.


## Run locally

```bash
git clone https://github.com/0nonymous/Breadboard-CPU-Simulator.git
cd Breadboard-CPU-Simulator
python3 -m http.server 8000
```

Open [localhost:8000](http://localhost:8000). Internet access is needed for the pinned PyScript runtime. Select **Emulation → Run** to play Snake. Use arrow keys or click and hold keypad buttons.

## Programming workspace
Select **Programming**, enter assembly, and choose **Assemble & Load** to replace the ROM, reset the CPU and return to Emulation paused. Assemble alone shows the labels, byte count and hex listing. Export BIN saves the padded 2048-byte image; Save source exports the assembly text; Open source imports a previously saved .asm, .s or .txt file into the editor. Importing does not assemble or execute it. No server or external assembler is needed.

The browser adaptation of the original `assembler_3.py` preserves its opcode table, hexadecimal operands (`$`, `@`, `#`, `&`), little-endian addresses, labels, `org @`, `byt $` and `end`. It accepts flexible whitespace and inline semicolon comments, and checks bounds, overlaps and unresolved labels. The original assembler's FPGA instructions `ila`, `ilx`, `isa`, `isx` can be exported but are blocked from direct loading because the current simulator does not implement them. The editor is session-only; save source before refreshing and reopen the saved file to continue.

Example (all operands are hexadecimal):

```asm
  lda $05
  add $03
  sta @0800
loop:
  jmp @loop
  end
```

Choose **Assemble & Load**, then **Run**. The program stores `08` at RAM address `0800` and loops.

## Bring your own machine code

Upload a `.py` ROM containing a literal `rom = [0x00, ...]` assignment, or a raw `.bin` / `.rom` file. Images must contain 1–2048 bytes and are zero-padded. Python uploads are parsed as data, not executed. **Download binary** exports the full 2048-byte ROM. Uploaded programs are temporary.

To register a built-in program, place its file in the repository root, add its entry to `PROGRAMS` in `programs.py`, and add the corresponding mapping under `[files]` in `pyscript_via.toml`:

```python
("keypad", "keypad.bin"),
```

```toml
"./keypad.bin" = "./keypad.bin"
```

Reload the page. The keypad ROM is already bundled; the example illustrates how to register another program.

## Source layout

| File | Purpose |
| :--- | :--- |
| `engine_via.py` | Microcycle execution and ROM loading |
| `modules_via.py` | Digital hardware and peripheral models |
| `code_old.py` | Microcode definitions |
| `gui_via_static.py` | Browser interface and display updates |
| `assembler_3.py` | Two-pass assembler used by the Programming workspace |
| `programs.py` | Built-in ROM registry |
| `pyscript_via.toml` | Browser filesystem configuration |
| `index.html`, `style.css` | Interface layout and styling |
| `controller.webp` | Original controller artwork |

## Release history

- **v2.1.1** — Source import/export workflow and integrated assembly workspace.
- **v2.1.0** — Browser assembler, machine-code listing, label resolution and direct ROM loading.
- **v2.0.0** — Second major release: VGA terminal, keyboard, dual character ROMs, 18 built-in programs and redesigned Emulation mode.

The original CPU architecture and bundled machine code are preserved. This is a behavioral digital model, not an electrical timing simulation.

## License

Released under the [MIT License](LICENSE). External PyScript/Pyodide runtime components are distributed separately under their own license terms.

---

<div align="center">

**Arjun Raj Singh** · [Portfolio](https://0nonymous.github.io/) · [GitHub](https://github.com/0nonymous)

</div>
