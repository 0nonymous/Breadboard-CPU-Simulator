class vga_chargen:
  BASE = 0xfc00
  SIZE = 512
  COLS = 25
  ROWS = 16

  def __init__(self, pattern, memory=None):
    self.memory = [0] * self.SIZE if memory is None else memory
    self.set_pattern(pattern)

  def set_pattern(self, pattern):
    pattern = bytes(pattern)
    if len(pattern) not in (2040, 2048):
      raise ValueError('Character ROM must be 2040 or 2048 bytes')
    self.char_pattern = pattern
    pattern = pattern.ljust(2048, b"\x00")
    self.glyphs = tuple(tuple(tuple((pattern[c*8+r] >> x) & 1 for x in range(8)) for r in range(8)) for c in range(256))
    self.previous = None

  def changes(self, memory=None, scroll=0):
    if memory is not None and memory is not self.memory:
      self.memory = memory
      self.previous = None
    base = self.BASE if len(self.memory) >= self.BASE+self.SIZE else 0
    if len(self.memory) < base+self.SIZE:
      raise ValueError('Framebuffer too small')
    frame = bytes(self.memory[base:base+self.SIZE])
    frame = bytes(frame[((y + scroll) & 15)*32+x] for y in range(16) for x in range(32))
    old = self.previous
    self.previous = frame
    return [(x,y,self.glyphs[frame[y*32+x]]) for y in range(self.ROWS) for x in range(self.COLS) if old is None or frame[y*32+x] != old[y*32+x]]
