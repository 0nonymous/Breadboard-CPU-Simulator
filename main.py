import modules
import code_old
import keyboard
import time
import assembled_jsr


class SimControls:
  def __init__(self):
    self.reset_req = False
    self.paused = False
    self.step_req = False
    self.cycle = 0


controls = SimControls()
keyboard.on_press_key('r', lambda _: setattr(controls, 'reset_req', True))
keyboard.on_press_key('p', lambda _: setattr(controls, 'paused', not controls.paused))
keyboard.on_press_key('space', lambda _: setattr(controls, 'step_req', True))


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

memory = modules.memory(assembled_jsr.rom)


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
    print("-----" + status + "-----")
    print("A Register: " + str(a.data))
    print("B Register: " + str(b.data))
    print("X Register: " + str(x.data))
    print("SP Register: " + str(sp.data))
    print("IR Register: " + str(ir.data))
    print("PC Register: " + str(pc.data))
    print("MAR Register: " + str(mar.data))
    print("C Flag: " + str(f.c))
    print("S Flag: " + str(f.s))
    print("Z Flag: " + str(f.z))
    print("STEP COUNTER Register: " + str(step_counter.data))
    print("----------")


reset()
while (True):
  # check if reset
  if (controls.reset_req):
    reset()
    controls.reset_req = False
    print_status("RESET")

  while (controls.paused and not controls.step_req):
    pass

  controls.step_req = False

  # start the cycle
  print_status("CYCLE " + str(controls.cycle) + " ----- INSTRUCTION " + str(controls.cycle // 8) + " START")

  # microcode fetch
  if step_counter.read():
    microcode = code_old.code[ir.read_2()][step_counter.read()-1]
  else:
    microcode = code_old.fetch

  print("-----CONTROL SIGNALS ASSERTED: " + str(microcode) + "-----")

  # do the combinational stuff first
  # data bus first
  # and, or, shl, add, pcl, pch, f, x, b, a
  data_bus = 0
  c_bus = 0


  # alu assertions
  wc = 0
  sub = 0

  if "WC" in microcode:
    wc = 1
  if "SUB" in microcode:
    sub = 1

  if "SHL" in microcode:  # sic
    print("-SHR WC:" + str(wc))
    (data_bus, c_bus) = alu.shr_op(a.read_2(), f.read_c(), wc)
  elif "ADD" in microcode:
    print("-ALU IS DOING ADD WC:" + str(wc) + " SUB: " + str(sub))
    (data_bus, c_bus) = alu.add_op(a.read_2(), b.read_2(), f.read_c(), wc, sub)
  elif "OR" in microcode:
    print("-ALU IS DOING OR")
    data_bus = alu.or_op(a.read_2(), b.read_2())
  elif "AND" in microcode:
    print("-ALU IS DOING AND")
    data_bus = alu.and_op(a.read_2(), b.read_2())


  # register outs
  if "PCL OUT" in microcode:
    pc.oe_l_set()
    print("-PCL OUT")
  elif "PCH OUT" in microcode:
    pc.oe_h_set()
    print("-PCH OUT")
  elif "F OUT" in microcode:
    f.oe_set()
    print("-F OUT")
  elif "X OUT" in microcode:
    x.oe_1_set()
    print("-X OUT")
  elif "B OUT" in microcode:
    b.oe_1_set()
    print("-B OUT")
  elif "A OUT" in microcode:
    a.oe_1_set()
    print("-A OUT")

  data_bus += pc.read_l() + pc.read_h() + f.read() + x.read_1() + b.read_1() + a.read_1()

  # address bus
  address_bus = 0
  offset_bus = 0
  final_address = 0

  if "PC OUT" in microcode:
    pc.oe_set()
    print("-PC OUT")
  elif "MAR OUT" in microcode:
    mar.oe_set()
    print("-MAR OUT")
  elif "SP OUT" in microcode:
    sp.oe_1_set()
    address_bus += 0xff00
    print("-SP OUT")
  if "X OFF" in microcode:
    x.oe_3_set()
    print("-X OFF")

  address_bus += pc.read() + mar.read() + sp.read_1()
  offset_bus += x.read_3()
  final_address = address_bus + offset_bus


  # memory read
  if "OE" in microcode:
    memory.oe_set()

  data_bus += memory.read(final_address)


  # loading
  # x, a, b, ir, marh, marl, memory, pch, pcl
  if "X SET" in microcode:
    x.we_set()
    print("-X SET")
  elif "A SET" in microcode:
    a.we_set()
    print("-A SET")
  elif "B SET" in microcode:
    b.we_set()
    print("-B SET")
  elif "IR SET" in microcode:
    ir.we_set()
    print("-IR SET")
  elif "MARH SET" in microcode:
    mar.we_h_set()
    print("-MARH SET")
  elif "MARL SET" in microcode:
    mar.we_l_set()
    print("-MARL SET")
  elif "WE" in microcode:
    memory.we_set()
    print("-WE SET")
  elif "PCH SET" in microcode:
    print("-PCH SET?")
    if "U JMP" in microcode:
      pc.we_h_set()
      print("--JMP")
    elif "s jmp" in microcode:
      if "Z JMP" in microcode and not f.read_z():
        print("--BNE")
        pc.we_h_set()
      elif "C JMP" in microcode and not f.read_c():
        print("--BCC")
        pc.we_h_set()
      elif "s jmp" in microcode and not f.read_s():
        print("--BPL")
        pc.we_h_set()
    else:
      if "Z JMP" in microcode and f.read_z():
        print("--BEQ")
        pc.we_h_set()
      elif "C JMP" in microcode and f.read_c():
        print("--BCS")
        pc.we_h_set()
      elif "s jmp" in microcode and f.read_s():
        print("--BNE")
        pc.we_h_set()
      else:
        print("--NO")
  elif "PCL SET" in microcode:
    print("-PCL SET?")
    if "U JMP" in microcode:
      pc.we_l_set()
      print("--JMP")
    elif "s jmp" in microcode:
      if "Z JMP" in microcode and not f.read_z():
        print("--BNE")
        pc.we_l_set()
      elif "C JMP" in microcode and not f.read_c():
        print("--BCC")
        pc.we_l_set()
      elif "s jmp" in microcode and not f.read_s():
        print("--BPL")
        pc.we_l_set()
    else:
      if "Z JMP" in microcode and f.read_z():
        print("--BEQ")
        pc.we_l_set()
      elif "C JMP" in microcode and f.read_c():
        print("--BCS")
        pc.we_l_set()
      elif "s jmp" in microcode and f.read_s():
        print("--BNE")
        pc.we_l_set()
      else:
        print("--NO")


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

  # cycle end
  print("--DATA BUS: " + str(data_bus))
  print("--ADDRESS BUS: " + str(final_address))

  #print_status("CYCLE " + str(controls.cycle) + " ----- INSTRUCTION " + str(controls.cycle // 8) + " START")
  controls.cycle += 1
  time.sleep(0.5)