class reg_8:
  def __init__(self):
    self.data = 0
    self.data_new = 0
    self.we = 0
    self.oe_1 = 0
    self.oe_3 = 0

  def reset(self):
    self.data = 0
    self.data_new = 0

  def reset_h(self):
    self.data = 255
    self.data_new = 255

  def inc(self):
    self.data_new += 1
    if self.data_new > 255:
      self.data_new = 0

  def dec(self):
    self.data_new -= 1
    if self.data_new < 0:
      self.data_new = 255

  def load(self, data):
    if self.we:
      self.data_new = data
    else:
      self.data_new = self.data

  def oe_1_set(self):
    self.oe_1 = 1

  def oe_3_set(self):
    self.oe_3 = 1

  def we_set(self):
    self.we = 1

  def read_1(self):
    if self.oe_1:
      return self.data
    else:
      return 0

  def read_3(self):
    if self.oe_3:
      return self.data
    else:
      return 0

  def read_2(self):
    return self.data

  def update(self):
    self.data = self.data_new

  def deassert(self):
    self.we = 0
    self.oe_1 = 0
    self.oe_3 = 0


class reg_16:
  def __init__(self):
    self.data = 0
    self.data_new = 0
    self.we_l = 0
    self.we_h = 0
    self.oe = 0
    self.oe_l = 0
    self.oe_h = 0

  def reset(self):
    self.data = 0
    self.data_new = 0

  def inc(self):
    self.data_new += 1
    if self.data_new > 2**16 - 1:
      self.data_new = 0

  def dec(self):
    self.data_new -= 1
    if self.data_new < 0:
      self.data_new = 2**16 - 1

  def load(self, data):
    if self.we_l:
      self.data_new = data + (self.data & 0xff00)
    elif self.we_h:
      self.data_new = (256*data) + (self.data & 0x00ff)
    else:
      self.data_new = self.data

  def oe_set(self):
    self.oe = 1

  def oe_l_set(self):
    self.oe_l = 1

  def oe_h_set(self):
    self.oe_h = 1

  def we_l_set(self):
    self.we_l = 1

  def we_h_set(self):
    self.we_h = 1

  def read(self):
    if self.oe:
      return self.data
    else:
      return 0

  def read_l(self):
    if self.oe_l:
      return self.data & 0x00ff
    else:
      return 0

  def read_h(self):
    if self.oe_h:
      return self.data // 256
    else:
      return 0

  def update(self):
    self.data = self.data_new

  def deassert(self):
    self.we_l = 0
    self.we_h = 0
    self.oe = 0
    self.oe_l = 0
    self.oe_h = 0


class alu:
  def __init__(self):
    pass

  def add_op(self, a, b, c_in, wc, sub):
    if sub:
      if wc:
        if c_in:
          s = a-b
        else:
          s = a-b-1
      else:
        s = a-b
    else:
      if wc:
        if c_in:
          s = a+b+1
        else:
          s = a+b
      else:
        s = a+b

    c_out = sub ^ ((s & 0x100) // 256)

    if s < 0:
      s = 256 + s
    elif s > 255:
      s = s - 256

    return (s, c_out)

  def and_op(self, a, b):
    s = a&b
    return s

  def or_op(self, a, b):
    s = a|b
    return s

  def shr_op(self, a, c_in, wc):
    c_out = a % 2
    s = a // 2
    if wc:
      if c_in:
        s += 128
    return (s, c_out)

  def alu_op(self, a, b, c_in, wc, sub, add_e, and_e, or_e, shr_e):
    if add_e:
      return self.add_op(a, b, c_in, wc, sub)
    elif and_e:
      return (self.and_op(a, b), c_in)
    elif or_e:
      return (self.or_op(a, b), c_in)
    elif shr_e:
      return self.shr_op(a, c_in, wc)
    else:
      return (0, c_in)


class step_counter:
  def __init__(self):
    self.data = 0

  def update(self):
    self.data += 1
    if self.data > 7:
      self.data = 0

  def reset(self):
    self.data = 0

  def read(self):
    return self.data


class simplified_via:
  def __init__(self):
    self.input_a = 0
    self.input_b = 0
    self.reset()

  def reset(self):
    self.dir_a = self.new_dir_a = 0
    self.dir_b = self.new_dir_b = 0
    self.internal_a = self.new_internal_a = 0
    self.internal_b = self.new_internal_b = 0
    self.deassert()

  def oe_set(self):
    self.oe = 1

  def we_set(self):
    self.we = 1

  def ce_set(self):
    self.ce = 1

  def deassert(self):
    self.oe = self.we = self.ce = 0

  def peek(self, address):
    if address == 0:
      return (self.internal_b & self.dir_b) | (self.input_b & ~self.dir_b)
    elif address == 1:
      return (self.internal_a & self.dir_a) | (self.input_a & ~self.dir_a)
    elif address == 2:
      return self.dir_b
    elif address == 3:
      return self.dir_a
    return 0

  def read(self, address):
    return self.peek(address) if self.oe and self.ce else 0

  def write(self, data, address):
    if self.we and self.ce:
      data &= 0xff
      if address == 0:
        self.new_internal_b = data
      elif address == 1:
        self.new_internal_a = data
      elif address == 2:
        self.new_dir_b = data
      elif address == 3:
        self.new_dir_a = data

  def read_a(self):
    return self.internal_a & self.dir_a

  def read_b(self):
    return self.internal_b & self.dir_b

  def set_a(self, data):
    self.input_a = data & 0xff

  def set_b(self, data):
    self.input_b = data & 0xff

  def update(self):
    self.dir_a = self.new_dir_a
    self.dir_b = self.new_dir_b
    self.internal_a = self.new_internal_a
    self.internal_b = self.new_internal_b


class memory:
  def __init__(self, rom):
    self.data = list(rom)
    if len(self.data) > 2048:
      raise ValueError('ROM exceeds 2 KB')
    self.data.extend([0] * (65536 - len(self.data)))
    self.data_new = 0
    self.address_update = 0
    self.pending = False
    self.we = self.oe = 0
    self.via_1 = simplified_via()
    self.via_2 = simplified_via()

  def device(self, address):
    if (address & 0xfff0) == 0xfee0:
      return self.via_1
    if (address & 0xfff0) == 0xfef0:
      return self.via_2
    return None

  def oe_set(self):
    self.oe = 1

  def we_set(self):
    self.we = 1

  def peek(self, address):
    address &= 0xffff
    via = self.device(address)
    return via.peek(address & 3) if via is not None else self.data[address]

  def read(self, address):
    if not self.oe:
      return 0
    address &= 0xffff
    via = self.device(address)
    if via is not None:
      via.ce_set()
      via.oe_set()
      return via.read(address & 3)
    return self.data[address]

  def write(self, data, address):
    if not self.we:
      return
    address &= 0xffff
    via = self.device(address)
    if via is not None:
      via.ce_set()
      via.we_set()
      via.write(data, address & 3)
    elif address >= 0x0800:
      self.data_new = data & 0xff
      self.address_update = address
      self.pending = True

  def update(self):
    if self.pending:
      self.data[self.address_update] = self.data_new
      self.pending = False
    self.via_1.update()
    self.via_2.update()

  def deassert(self):
    self.we = self.oe = 0
    self.via_1.deassert()
    self.via_2.deassert()

  def reset(self):
    self.pending = False
    self.via_1.reset()
    self.via_2.reset()
    self.deassert()


class flags_reg:
  def __init__(self):
    # lsb c, s, z msb
    self.c = 0
    self.s = 0
    self.z = 0

    self.c_new = 0
    self.s_new = 0
    self.z_new = 0

    self.we_sz = 0
    self.we_c = 0

    self.oe = 0

  def reset(self):
    self.c = 0
    self.s = 0
    self.z = 0

    self.c_new = 0
    self.s_new = 0
    self.z_new = 0

  def we_set_sz(self):
    self.we_sz = 1

  def we_set_c(self):
    self.we_c = 1

  def load_sz(self, data):
    if self.we_sz:
      self.s_new = (data&0x80) // 128
      self.z_new = (data == 0)
    else:
      self.s_new = self.s
      self.z_new = self.z

  def load_c(self, c_in):
    if self.we_c:
      self.c_new = c_in
    else:
      self.c_new = self.c

  def load_f(self, data):  # in the original design doesn't work properly as the microcoding never calls it
    self.c_new = (data&0x01)
    self.s_new = (data&0x02) // 2
    self.z_new = (data&0x04) // 4

  def oe_set(self):
    self.oe = 1

  def clr(self):
    self.c_new = 0
    self.s_new = 0
    self.z_new = 0

  def read(self):
    if self.oe:
      return 4*self.z + 2*self.s + self.c
    else:
      return 0

  def read_c(self):
    return self.c

  def read_s(self):
    return self.s

  def read_z(self):
    return self.z

  def update(self):
    self.s = self.s_new
    self.c = self.c_new
    self.z = self.z_new

  def deassert(self):
    self.we_c = 0
    self.we_sz = 0
    self.oe = 0

  

class led_matrix:
  def __init__(self):
    # port b is gnd rows
    # port a is positive columns
    pass

  def get_pixels(self, port_a, port_b):
    screen = []
    for x in range(8):
      if port_b & 2**x != 0:
        screen.append([0,0,0,0,0,0,0,0])
      else:
        row = []
        for y in range(8):
          row.append(int(bool(port_a & 2**y)))
        screen.append(row)
    return screen


class keypad:
  def __init__(self):
    self.pressed = [
      [False, False, False, False],
      [False, False, False, False],
      [False, False, False, False],
      [False, False, False, False]
    ]

    #123A

  def get_press(self, port_a):
    port_a = port_a & 0x0F
    for x in range(4):
      if port_a & 2**x != 0:
        port_a = port_a | (self.pressed[x][3] * 128 + self.pressed[x][2] * 64 + self.pressed[x][1] * 32 + self.pressed[x][0] * 16)
    return port_a


class keyboard:
  """Binary column select, four active-high return lines."""
  def __init__(self):
    self.pressed = [[False]*4 for _ in range(16)]

  def get_press(self, port_b):
    column = port_b & 0x0f
    return column | sum(int(pressed) << (row+4)
                        for row, pressed in enumerate(self.pressed[column]))
