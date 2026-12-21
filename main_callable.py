import os
import modules
import code_old
import keyboard
import time
import assembled_jsr
import importlib

# Enable ANSI escape colors on Windows terminals natively
os.system("")


class Color:
  RESET = "\033[0m"
  BOLD = "\033[1m"
  DIM = "\033[2m"
  CYAN = "\033[96m"
  YELLOW = "\033[93m"
  GREEN = "\033[92m"
  MAGENTA = "\033[95m"
  BLUE = "\033[94m"
  RED = "\033[91m"


class SimControls:
  def __init__(self):
    self.reset_req = False
    self.paused = False
    self.step_req = False
    self.inst_mode = False  # False = micro-cycle mode, True = full-instruction mode
    self.cycle = 0


rom_name = input("Enter ROM python module name (default: assembled_jsr): ").strip()
if not rom_name:
  rom_name = "assembled_jsr"
if rom_name.endswith(".py"):
  rom_name = rom_name[:-3]

rom_module = importlib.import_module(rom_name)
print(f"Loaded {rom_name}.py ({len(rom_module.rom)} bytes)")


controls = SimControls()
keyboard.on_press_key('r', lambda _: setattr(controls, 'reset_req', True))
keyboard.on_press_key('p', lambda _: setattr(controls, 'paused', not controls.paused))
keyboard.on_press_key('space', lambda _: setattr(controls, 'step_req', True))
keyboard.on_press_key('m', lambda _: setattr(controls, 'inst_mode', not controls.inst_mode))


a = modules.reg_8()
b = modules.reg_8()
x = modules.reg_8()
sp = modules.reg_8()
ir = modules.reg_8()
pc = modules.reg_16()
mar = modules.reg_16()
alu = modules.alu()
f = modules.flags_reg()
step_counter = modules.step_counter()

memory = modules.memory(list(rom_module.rom))

opcodes = {
    0x00: 'lda $',
    0x01: 'lda @',
    0x02: 'lda #',
    0x03: 'lda &',
    0x04: 'ldx $',
    0x05: 'ldx @',
    0x06: 'ldx #',
    0x07: 'ldx &',
    0x08: 'inx',
    0x09: 'dex',
    0x0a: 'txa',
    0x0b: 'tax',
    0x0c: 'add $',
    0x0d: 'add @',
    0x0e: 'add #',
    0x0f: 'add &',
    0x10: 'sub $',
    0x11: 'sub @',
    0x12: 'sub #',
    0x13: 'sub &',
    0x14: 'adc $',
    0x15: 'adc @',
    0x16: 'adc #',
    0x17: 'adc &',
    0x18: 'sbc $',
    0x19: 'sbc @',
    0x1a: 'sbc #',
    0x1b: 'sbc &',
    0x1c: 'and $',
    0x1d: 'and @',
    0x1e: 'and #',
    0x1f: 'and &',
    0x20: 'orr $',
    0x21: 'orr @',
    0x22: 'orr #',
    0x23: 'orr &',
    0x24: 'shr',
    0x25: 'shl',
    0x26: 'ror',
    0x27: 'rol',
    0x28: 'sta @',
    0x29: 'sta #',
    0x2a: 'sta &',
    0x2b: 'stx @',
    0x2c: 'stx #',
    0x2d: 'stx &',
    0x2e: 'pla',
    0x2f: 'pha',
    0x30: 'plx',
    0x31: 'phx',
    0x32: 'plf',
    0x33: 'phf',
    0x34: 'xla',
    0x35: 'xlx',
    0x36: 'jsr @',
    0x37: 'rsr',
    0x38: 'clf',
    0x39: 'msk',
    0x3a: 'umk',
    0x3b: 'jmp @',
    0x3c: 'beq @',
    0x3d: 'bne @',
    0x3e: 'bmi @',
    0x3f: 'bpl @',
    0x40: 'bcs @',
    0x41: 'bcc @',
}


def reverse_transcriptase():  # run after T0 update when IR has the opcode and PC points to operand 1
  instruction = opcodes.get(ir.data, f"UNK(0x{ir.data:02X})")
  if len(instruction) == 3 or instruction.startswith("UNK"):
    return (instruction, 0x00, 0x00)
  elif instruction[-1] == "$":  # 8 bit operand
    return (instruction, memory.data[pc.data], 0x00)
  else:  # 16 bit operand: first is low byte (LSB), second is high byte (MSB)
    return (instruction, memory.data[pc.data], memory.data[pc.data + 1])


def format_disassembly(inst_tuple):
  mnemonic, b1, b2 = inst_tuple
  if len(mnemonic) == 3 or mnemonic.startswith("UNK"):
    return mnemonic
  elif mnemonic[-1] == "$":
    return f"{mnemonic}0x{b1:02X} ({b1})"
  else:
    addr16 = (b2 << 8) | b1
    return f"{mnemonic}0x{addr16:04X} (lo=0x{b1:02X}, hi=0x{b2:02X})"


def fmt8(val):
  return f"{val:3d} (0x{val:02X})"


def fmt16(val):
  return f"{val:5d} (0x{val:04X})"


def reset():
  a.reset()
  b.reset()
  x.reset()
  sp.reset_h()
  ir.reset()
  pc.reset()
  mar.reset()
  f.reset()
  step_counter.reset()
  controls.cycle = 0


def print_status(status):
  print(f"\n{Color.BOLD}{Color.BLUE}==================== {status} ===================={Color.RESET}")
  print(f"  {Color.MAGENTA}A: {fmt8(a.data)} | B: {fmt8(b.data)} | X: {fmt8(x.data)} | SP: {fmt8(sp.data)}{Color.RESET}")
  print(f"  {Color.CYAN}IR: {fmt8(ir.data)} | T-Step: {step_counter.data}/7 | Flags: [Z={f.z} S={f.s} C={f.c}]{Color.RESET}")
  print(f"  {Color.GREEN}PC: {fmt16(pc.data)} | MAR: {fmt16(mar.data)}{Color.RESET}")
  print(f"{Color.BOLD}{Color.BLUE}{'=' * (42 + len(status))}{Color.RESET}")


def print_regs_line(prefix="REGS"):
  print(
      f"  {Color.MAGENTA}{prefix}: "
      f"A={a.data:02X} B={b.data:02X} X={x.data:02X} SP={sp.data:02X} IR={ir.data:02X} | "
      f"{Color.GREEN}PC={pc.data:04X} MAR={mar.data:04X} | "
      f"{Color.CYAN}Z={f.z} S={f.s} C={f.c}{Color.RESET}"
  )


def step(verbose=True):
  t_now = step_counter.read()

  # microcode fetch
  if t_now:
    microcode = code_old.code[ir.read_2()][t_now - 1]
  else:
    microcode = code_old.fetch

  # combinational logic: data bus
  data_bus = 0
  c_bus = 0

  # alu assertions
  wc = 1 if "WC" in microcode else 0
  sub = 1 if "SUB" in microcode else 0

  if "SHL" in microcode:  # sic
    (data_bus, c_bus) = alu.shr_op(a.read_2(), f.read_c(), wc)
  elif "ADD" in microcode:
    (data_bus, c_bus) = alu.add_op(a.read_2(), b.read_2(), f.read_c(), wc, sub)
  elif "OR" in microcode:
    data_bus = alu.or_op(a.read_2(), b.read_2())
  elif "AND" in microcode:
    data_bus = alu.and_op(a.read_2(), b.read_2())

  # register outs
  if "PCL OUT" in microcode:
    pc.oe_l_set()
  elif "PCH OUT" in microcode:
    pc.oe_h_set()
  elif "F OUT" in microcode:
    f.oe_set()
  elif "X OUT" in microcode:
    x.oe_1_set()
  elif "B OUT" in microcode:
    b.oe_1_set()
  elif "A OUT" in microcode:
    a.oe_1_set()

  data_bus += pc.read_l() + pc.read_h() + f.read() + x.read_1() + b.read_1() + a.read_1()

  # address bus
  address_bus = 0
  offset_bus = 0

  if "PC OUT" in microcode:
    pc.oe_set()
  elif "MAR OUT" in microcode:
    mar.oe_set()
  elif "SP OUT" in microcode:
    sp.oe_1_set()
    address_bus += 0xff00
  if "X OFF" in microcode:
    x.oe_3_set()

  address_bus += pc.read() + mar.read() + sp.read_1()
  offset_bus += x.read_3()
  final_address = address_bus + offset_bus

  # memory read
  if "OE" in microcode:
    memory.oe_set()

  data_bus += memory.read(final_address)

  # loading
  if "X SET" in microcode:
    x.we_set()
  elif "A SET" in microcode:
    a.we_set()
  elif "B SET" in microcode:
    b.we_set()
  elif "IR SET" in microcode:
    ir.we_set()
  elif "MARH SET" in microcode:
    mar.we_h_set()
  elif "MARL SET" in microcode:
    mar.we_l_set()
  elif "WE" in microcode:
    memory.we_set()
  elif "PCH SET" in microcode:
    if "U JMP" in microcode:
      pc.we_h_set()
    elif "s jmp" in microcode:
      if "Z JMP" in microcode and not f.read_z():
        pc.we_h_set()
      elif "C JMP" in microcode and not f.read_c():
        pc.we_h_set()
      elif "s jmp" in microcode and not f.read_s():
        pc.we_h_set()
    else:
      if "Z JMP" in microcode and f.read_z():
        pc.we_h_set()
      elif "C JMP" in microcode and f.read_c():
        pc.we_h_set()
      elif "s jmp" in microcode and f.read_s():
        pc.we_h_set()
  elif "PCL SET" in microcode:
    if "U JMP" in microcode:
      pc.we_l_set()
    elif "s jmp" in microcode:
      if "Z JMP" in microcode and not f.read_z():
        pc.we_l_set()
      elif "C JMP" in microcode and not f.read_c():
        pc.we_l_set()
      elif "s jmp" in microcode and not f.read_s():
        pc.we_l_set()
    else:
      if "Z JMP" in microcode and f.read_z():
        pc.we_l_set()
      elif "C JMP" in microcode and f.read_c():
        pc.we_l_set()
      elif "s jmp" in microcode and f.read_s():
        pc.we_l_set()

  x.load(data_bus)
  a.load(data_bus)
  b.load(data_bus)
  ir.load(data_bus)
  mar.load(data_bus)
  pc.load(data_bus)
  memory.write(data_bus, final_address)

  # counters & flags (must run AFTER .load() so data_new isn't overwritten)
  if "PC INC" in microcode:
    pc.inc()
  if "MAR INC" in microcode:
    mar.inc()
  if "X INC" in microcode:
    x.inc()
  if "X DEC" in microcode:
    x.dec()
  if "SP INC" in microcode:
    sp.inc()
  if "SP DEC" in microcode:
    sp.dec()

  if "SZ SET" in microcode:
    f.we_set_sz()
  if "C SET" in microcode:
    f.we_set_c()

  f.load_sz(data_bus)
  f.load_c(c_bus)

  if "F CLEAR" in microcode:
    f.clr()

  # sequential updates
  a.update()
  b.update()
  x.update()
  sp.update()
  ir.update()
  pc.update()
  mar.update()
  f.update()
  step_counter.update()
  memory.update()

  a.deassert()
  b.deassert()
  x.deassert()
  sp.deassert()
  ir.deassert()
  pc.deassert()
  mar.deassert()
  f.deassert()
  memory.deassert()

  if verbose:
    if t_now == 0:
      decoded = format_disassembly(reverse_transcriptase())
      print(f"\n{Color.BOLD}{Color.CYAN}{'=' * 70}")
      print(f" >>> NEW INSTRUCTION #{controls.cycle // 8} @ 0x{final_address:04X}:  {decoded}")
      print(f"{'=' * 70}{Color.RESET}")

    sigs = ", ".join(microcode) if microcode else "NOP"
    print(f"  {Color.DIM}[Cyc {controls.cycle:04d} | T{t_now}]{Color.RESET} {Color.YELLOW}CTRL: [{sigs}]{Color.RESET}")
    print(f"               {Color.GREEN}BUS : Addr=0x{final_address:04X} | Data=0x{data_bus:02X} ({data_bus}){Color.RESET}")
    print_regs_line("             REGS")

  controls.cycle += 1


def step_instruction(verbose=True):
  inst_num = controls.cycle // 8
  inst_addr = pc.data

  # Run T0 silently so IR latches the opcode and PC points at operand 1
  step(verbose=False)
  decoded = format_disassembly(reverse_transcriptase())

  # Finish T1..T7 silently using the exact same step() core
  while step_counter.read() != 0:
    step(verbose=False)

  if verbose:
    print(f"\n{Color.BOLD}{Color.CYAN}[Inst #{inst_num:04d} @ 0x{inst_addr:04X}]  {decoded}{Color.RESET}")
    print_regs_line("  STATE")


if __name__ == "__main__":
  reset()
  print_status("BOOT  (Keys: [R]=Reset | [P]=Pause | [SPACE]=Step | [M]=Toggle Cycle/Inst Mode)")
  while True:
    if controls.reset_req:
      reset()
      controls.reset_req = False
      print_status("RESET")

    while controls.paused and not controls.step_req:
      time.sleep(0.01)

    controls.step_req = False

    if controls.inst_mode:
      step_instruction(verbose=True)
    else:
      step(verbose=True)
      time.sleep(0.5)