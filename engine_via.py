import modules_via as modules
import code_old
import importlib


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

memory = None
matrix = modules.led_matrix()
keypad_device = modules.keypad()
keyboard_device = modules.keyboard()
screen = matrix.get_pixels(0, 255)
cycle = 0
last_cycle = None
decoded = None
instruction_address = None


def init(rom_name="snake"):
  global memory
  if not rom_name:
    rom_name = "snake"
  if rom_name.lower().endswith((".bin", ".rom")):
    with open(rom_name, "rb") as file:
      return load_rom(file.read())
  if rom_name.endswith(".py"):
    rom_name = rom_name[:-3]

  rom_module = importlib.import_module(rom_name)
  return load_rom(rom_module.rom)


def load_rom(image):
  global memory
  image = bytes(image)
  if not 1 <= len(image) <= 2048:
    raise ValueError('ROM must contain 1–2048 bytes')
  image = image.ljust(2048, b"\x00")
  memory = modules.memory(image)
  return reset()


def export_rom():
  return bytes(memory.data[:2048])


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
    return (instruction, memory.peek(pc.data), 0x00)
  else:  # 16 bit operand: first is low byte (LSB), second is high byte (MSB)
    return (instruction, memory.peek(pc.data), memory.peek(pc.data + 1))


def format_disassembly(inst_tuple):
  mnemonic, b1, b2 = inst_tuple
  if len(mnemonic) == 3 or mnemonic.startswith("UNK"):
    return mnemonic
  elif mnemonic[-1] == "$":
    return f"{mnemonic}0x{b1:02X} ({b1})"
  else:
    addr16 = (b2 << 8) | b1
    return f"{mnemonic}0x{addr16:04X} (lo=0x{b1:02X}, hi=0x{b2:02X})"


def preview_instruction():
  # Only decode at an instruction boundary; never modify IR or PC.
  if memory is None or step_counter.read() != 0:
    return None
  address = pc.data
  def byte(offset):
    return memory.peek(address + offset)
  try:
    opcode = byte(0)
    mnemonic = opcodes.get(opcode, f"UNK(0x{opcode:02X})")
    b1 = byte(1) if len(mnemonic) != 3 and not mnemonic.startswith("UNK") else 0
    b2 = byte(2) if len(mnemonic) != 3 and not mnemonic.startswith("UNK") and mnemonic[-1] != "$" else 0
    return {"address": address, "text": format_disassembly((mnemonic, b1, b2))}
  except IndexError:
    return None


def evaluate_keypad():
  if memory is not None:
    via = memory.via_1
    via.set_a(keypad_device.get_press(via.read_a()))
    via.set_b(keyboard_device.get_press(via.read_b()))


def reset():
  global screen
  screen = matrix.get_pixels(0, 255)
  a.reset()
  b.reset()
  x.reset()
  sp.reset_h()
  ir.reset()
  pc.reset()
  mar.reset()
  f.reset()
  step_counter.reset()
  if memory is not None:
    memory.reset()
    evaluate_keypad()
  global cycle, last_cycle, decoded, instruction_address
  cycle = 0
  last_cycle = None
  decoded = None
  instruction_address = None
  return get_state()


def get_state():
  return {
    "cycle": cycle,
    "screen": screen,
    "t_step": step_counter.read(),
    "instruction": decoded,
    "preview": preview_instruction(),
    "instruction_address": instruction_address,
    "registers": {
      "A": a.data,
      "B": b.data,
      "X": x.data,
      "SP": sp.data,
      "IR": ir.data,
      "PC": pc.data,
      "MAR": mar.data
    },
    "flags": {"Z": f.z, "S": f.s, "C": f.c},
    "current": current_signals(),
    "last_cycle": None if last_cycle is None else {
      **last_cycle, "microcode": list(last_cycle["microcode"])
    }
  }


def evaluate():
  # Evaluate the current ROM and buses without advancing the clock.
  if memory is None:
    return None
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

  return {"t_step": t_now, "microcode": list(microcode),
    "data_bus": data_bus, "address_bus": address_bus,
    "offset_bus": offset_bus, "final_address": final_address, "carry_bus": c_bus}


def clear_assertions():
  a.deassert()
  b.deassert()
  x.deassert()
  sp.deassert()
  ir.deassert()
  pc.deassert()
  mar.deassert()
  f.deassert()
  memory.deassert()


def current_signals():
  try:
    return evaluate()
  finally:
    if memory is not None:
      clear_assertions()


def step(snapshot=True):
  global cycle, last_cycle, decoded, instruction_address, screen
  if memory is None:
    raise RuntimeError("Call init() before stepping the CPU.")
  t_now = step_counter.read()

  bus = evaluate()
  microcode = bus["microcode"]
  data_bus = bus["data_bus"]
  address_bus = bus["address_bus"]
  offset_bus = bus["offset_bus"]
  final_address = bus["final_address"]
  c_bus = bus["carry_bus"]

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
    elif "N JMP" in microcode:
      if "Z JMP" in microcode and not f.read_z():
        pc.we_h_set()
      elif "C JMP" in microcode and not f.read_c():
        pc.we_h_set()
      elif "S JMP" in microcode and not f.read_s():
        pc.we_h_set()
    else:
      if "Z JMP" in microcode and f.read_z():
        pc.we_h_set()
      elif "C JMP" in microcode and f.read_c():
        pc.we_h_set()
      elif "S JMP" in microcode and f.read_s():
        pc.we_h_set()
  elif "PCL SET" in microcode:
    if "U JMP" in microcode:
      pc.we_l_set()
    elif "N JMP" in microcode:
      if "Z JMP" in microcode and not f.read_z():
        pc.we_l_set()
      elif "C JMP" in microcode and not f.read_c():
        pc.we_l_set()
      elif "S JMP" in microcode and not f.read_s():
        pc.we_l_set()
    else:
      if "Z JMP" in microcode and f.read_z():
        pc.we_l_set()
      elif "C JMP" in microcode and f.read_c():
        pc.we_l_set()
      elif "S JMP" in microcode and f.read_s():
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
  evaluate_keypad()
  via = memory.via_2
  screen = matrix.get_pixels(via.read_a(), via.read_b() | (~via.dir_b & 0xff))

  clear_assertions()

  if t_now == 0:
    decoded = format_disassembly(reverse_transcriptase())
    instruction_address = final_address

  # bus values and control signals from the completed microcycle
  last_cycle = {
    "cycle": cycle,
    "t_step": t_now,
    "microcode": list(microcode),
    "data_bus": data_bus,
    "address_bus": address_bus,
    "offset_bus": offset_bus,
    "final_address": final_address,
    "carry_bus": c_bus
  }

  cycle += 1
  if snapshot:
    return get_state()


def step_instruction():
  # Finish the current instruction, or execute a full one at T0
  state = step()
  while step_counter.read() != 0:
    state = step()
  return state
