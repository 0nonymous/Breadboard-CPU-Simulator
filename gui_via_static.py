import ast
from assembler_3 import assemble

def parse_python_rom(source):
    tree = ast.parse(source)
    if len(tree.body) != 1:
        raise ValueError('Expected a single rom = [...] assignment')
    node = tree.body[0]
    if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name) or node.targets[0].id != 'rom':
        raise ValueError('Expected rom = [...]')
    values = ast.literal_eval(node.value)
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 2048:
        raise ValueError('ROM must contain 1–2048 bytes')
    if any(type(v) is not int or not 0 <= v <= 255 for v in values):
        raise ValueError('ROM values must be integers from 0 to 255')
    return bytes(values).ljust(2048, b"\x00")

from pyscript import document, window
from pyodide.ffi import create_proxy, to_js
from js import Uint8Array, Blob, URL
from programs import PROGRAMS, FEATURED, DESCRIPTIONS
import engine_via as engine
from time import perf_counter
from vga_chargen import vga_chargen


def el(id):
  return document.getElementById(id)


ROMS = [
  ['SHL','ADD','PCL OUT','PCH OUT','F OUT','X OUT','B OUT','A OUT'],
  ['C SET','X SET','A SET','B SET','MAR OUT','PC OUT','AND','OR'],
  ['OE','WE','F CLEAR','M CLEAR','M PRESET',None,'M SET','SZ SET'],
  ['SP OUT','SP INC','SP DEC','X INC','X DEC','IR SET','MARH SET','MARL SET'],
  ['U JMP','C JMP','S JMP','Z JMP','WC','SUB','MAR INC','PC INC'],
  ['X OFF','PCH SET','PCL SET','N JMP',None,None,None,None]
]


class Register:
  def __init__(self, name, width=8, vertical=False, labels=None):
    self.width = width
    self.id = name.replace(' ', '-').lower()
    bits = ''.join(f'<div class="bit"><i class="led" id="{self.id}-{i}"></i>{labels[i] if labels else i}</div>' for i in (range(width-1,-1,-1) if name in ('Memory','IR','Step') else range(width)))
    self.html = f'<div id="{self.id}" class="register {"vertical" if vertical else ""}"><span class="regname">{name}</span><div class="bits">{bits}</div><div class="readout"><div><small>DEC</small><b id="{self.id}-dec">0</b></div><div><small>HEX</small><b id="{self.id}-hex">00</b></div></div></div>'

  def set_value(self, value):
    for i in range(self.width):
      el(f'{self.id}-{i}').classList.toggle('on', bool(value & (1 << i)))
    el(self.id+'-dec').textContent = str(value)
    el(self.id+'-hex').textContent = f'{value:0{(self.width+3)//4}X}'

  def set_activity(self, activity):
    node = el(self.id)
    for mode in ('out','set','count'):
      node.classList.toggle(mode, mode == activity)


class Simulator:
  def __init__(self):
    self.vga = None
    self.vga_context = el("vga-screen").getContext("2d")
    self.regs = {}
    self.proxies = []
    self.timer = None
    self.mode = "program"
    self.matrix_accumulator = 0
    self.address = 0
    self.program = "snake"
    self.rom_filename = "snake.bin"
    self.uploaded_rom = None
    self.uploaded_name = None
    featured = FEATURED
    groups = {}
    for title in ("★ Featured programs", "Other programs / experiments"):
      group = document.createElement("optgroup")
      group.label = title
      el("program").appendChild(group)
      groups[title] = group
    for name, label in sorted(PROGRAMS, key=lambda item: list(featured).index(item[0]) if item[0] in featured else len(featured)):
      option = document.createElement("option")
      option.value = name
      option.textContent = "★ " + featured[name] if name in featured else name
      groups["★ Featured programs" if name in featured else "Other programs / experiments"].appendChild(option)
    el("program").value = self.program
    self.describe_program()
    def reg(name, width=8, vertical=False, labels=None):
      widget = Register(name,width,vertical,labels)
      self.regs[name] = widget
      return widget.html
    left = reg('B')+reg('A')+reg('Flags',3,labels=['C','S','Z'])
    left += '<div class="info"><small>LAST FETCHED (IR)</small><br><strong id="decoded">—</strong><hr><small>NEXT INSTRUCTION (PC PREVIEW)</small><br><strong id="preview">—</strong><div id="detail"></div></div>'
    bus = reg('Data bus')
    alu_panel = '<section class="alu-panel"><h3>ALU · combinational</h3><div class="alu-inputs"><span>A <b id="alu-a">00</b></span><span>B <b id="alu-b">00</b></span><span>C in <b id="alu-cin">0</b></span></div><svg viewBox="0 0 240 78" class="alu-symbol"><path d="M25 5 H95 L120 24 L145 5 H215 L185 70 H55 Z"/><text x="120" y="51" text-anchor="middle" id="alu-op">Idle</text></svg><div class="alu-inputs"><span>Result <b id="alu-result">—</b></span><span>C bus <b id="alu-cout">0</b></span></div></section>'
    left = left.replace('<div class="info">', alu_panel+'<div class="info">',1)
    endpoints = ('A','B','X','Flags','PCH','PCL','ALU','IR','MARH','MARL','ROM','RAM','VIA 1','VIA 2')
    taps = ''.join(f'<div class="bus-tap" id="tap-{i}"><span>{name}</span><i class="tap-wire"></i><b class="tap-arrow">·</b></div>' for i,name in enumerate(endpoints))
    bus = '<section class="bus-panel"><div class="bus-heading"><strong>Shared 8-bit data bus</strong><span id="bus-source">—</span></div>'+bus+'<div class="bus-taps">'+taps+'</div><div class="bus-trunk"></div><div class="bus-caption" id="bus-destination">—</div></section>' 
    middle = ''.join(reg(n) for n in ('MARH','MARL','PCH','PCL','SP','X'))
    vertical = reg('IR',8,True)+reg('Step',3,True)
    address_taps = ''.join(f'<div class="bus-tap" id="addr-{name.lower()}"><span>{name}</span><i class="tap-wire"></i><b class="tap-arrow">·</b></div>' for name in ('PC','MAR','SP'))
    device_taps = ''.join(f'<div class="bus-tap" id="addr-device-{i}"><b class="tap-arrow">·</b><i class="tap-wire"></i><span>{name}</span></div>' for i,name in enumerate(('ROM','RAM','VIA 1','VIA 2')))
    wide = '<section class="address-panel"><div class="bus-heading"><strong>Shared 16-bit address bus</strong><span id="addr-source">—</span></div><div class="address-taps">'+address_taps+'</div><div class="bus-trunk" id="addr-trunk"></div>'+reg('Intermediate address',16)
    wide += '<div class="address-compute"><div class="address-input"><span>Base address [15:0]</span><b id="addr-base">0000</b><i class="address-wire" id="addr-base-wire"></i></div><div class="address-input"><span>X offset [7:0] · zero extended</span><b id="addr-offset">0000</b><i class="address-wire" id="addr-x-wire"></i></div><div class="address-adder"><strong>+</strong><span>16-bit address adder</span><b id="addr-equation">0000 + 0000 = 0000</b></div><i class="address-wire address-result-wire" id="addr-result-wire"></i></div>'
    wide += '<div class="bus-heading"><strong>Final address bus [15:0]</strong><span id="addr-target">—</span></div>'+reg('Final address',16)+'<div class="bus-trunk" id="addr-final-trunk"></div><div class="address-taps address-devices">'+device_taps+'</div><div class="bus-caption" id="addr-access">—</div></section>'+reg('Memory')
    wide += '<div class="memory"><label>Memory viewer <input id="memaddr" placeholder="Auto (hex)"><button id="follow">Follow bus</button></label><pre id="memdump"></pre></div>'
    banks = '<h2>Microcode / Control signals</h2>'
    for i in range(6):
      banks += f'<section class="bank"><h3>ROM {i}</h3>'
      for j,signal in enumerate(ROMS[i]):
        banks += f'<div class="signal" id="signal-{i}-{j}"><i class="led"></i>{signal or "—"}</div>'
      banks += '</section>'
    banks += '<div id="extra"></div>'
    el('cpu').innerHTML = f'<section class="core"><div class="stack left">{left}</div><div class="bus">{bus}</div><div class="stack">{middle}</div><div class="stack">{vertical}</div><div class="stack wide">{wide}</div></section><aside class="roms">{banks}</aside>'
    panels = []
    for number, base in ((1,0xfee0),(2,0xfef0)):
      rows = ''.join(reg(f'VIA {number} {label}') for label in ('Port A','Port B'))
      panels.append(f'<section class="via-card"><h3>VIA {number} · {base:04X}</h3>{rows}</section>')
    el('via-ports').innerHTML = '<h2>VIA ports</h2><p>Port LEDs show resolved pin values.</p><div class="via-grid">'+''.join(panels)+'</div>'
    el('matrix-pixels').innerHTML = ''.join(f'<i class="matrix-pixel" id="pixel-{x}-{y}"></i>' for x in range(8) for y in range(8))
    self.pixel_nodes = [[el(f'pixel-{x}-{y}') for y in range(8)] for x in range(8)]
    self.tick = create_proxy(lambda: self.action(engine.step, False))
    for id, fn in [('run',self.toggle),('step',lambda: self.action(engine.step)),('instruction',lambda: self.action(engine.step_instruction)),('reset',lambda: self.action(engine.reset)),('follow',self.follow)]:
      self.bind(id,'click',fn)
    self.fast_tick = create_proxy(self.run_batch)
    self.bind('sim-mode','click',lambda: self.switch_mode('simulation'))
    self.bind('program-mode','click',lambda: self.switch_mode('program'))
    self.bind('coding-mode','click',self.open_coding)
    self.bind('assemble','click',lambda: self.assemble_source())
    self.bind('assemble-load','click',lambda: self.assemble_source(load=True))
    self.bind('assembly-export','click',lambda: self.assemble_source(export=True))
    self.source_filename = 'program.asm'
    self.bind('source-export','click',lambda: self.save_bytes(el('assembly-source').value.encode('utf-8'), self.source_filename))
    self.bind('source-import','click',lambda: el('source-file').click())
    source_proxy = create_proxy(self.upload_source)
    self.proxies.append(source_proxy)
    el('source-file').addEventListener('change',source_proxy)
    self.bind('speed','input',self.speed)
    self.bind('program','change',self.change_program)
    self.bind('upload-rom','click',lambda: el('rom-file').click())
    self.bind('download-rom','click',self.download_rom)
    upload_proxy = create_proxy(self.upload_rom)
    self.proxies.append(upload_proxy)
    el('rom-file').addEventListener('change',upload_proxy)
    self.bind('memaddr','input',self.memory_view)
    self.bind('vga-font','change',self.select_font)
    self.bind('vga-upload','click',lambda: el('vga-file').click())
    font_proxy = create_proxy(self.upload_font)
    self.proxies.append(font_proxy)
    el('vga-file').addEventListener('change',font_proxy)
    self.select_font()
    self.build_keypad()
    self.build_terminal_keyboard()
    self.render(engine.init(dict(PROGRAMS)[self.program]))
    for id in ('run','step','instruction','reset','program','sim-mode','program-mode','coding-mode','upload-rom','download-rom'):
      el(id).disabled = False
    el('status').textContent = 'Paused'

  def select_font(self):
    name = el('vga-font').value
    filename = {'keyboard': 'chargen.bin', 'sequential': 'chargen_sequential.bin'}.get(name)
    if filename is None:
      if name == 'custom' and hasattr(self, 'custom_font'):
        self.set_font(self.custom_font)
      return
    try:
      with open(filename, 'rb') as font:
        self.set_font(font.read())
    except (OSError, ValueError) as error:
      el('vga-status').textContent = str(error)

  def set_font(self, pattern):
    self.vga = vga_chargen(pattern)
    el('vga-status').textContent = 'Character ROM loaded · 200 × 128 pixels'
    self.render_vga()

  async def upload_font(self, event):
    files = el('vga-file').files
    if not files.length:
      return
    file = files.item(0)
    el('vga-file').value = ''
    try:
      if file.size not in (2040, 2048):
        raise ValueError('Character ROM must be 2040 or 2048 bytes')
      self.set_font(bytes(Uint8Array.new(await file.arrayBuffer()).to_py()))
      select = el('vga-font')
      if select.options.length == 2:
        option = document.createElement('option')
        option.value = 'custom'
        select.appendChild(option)
      select.options.item(2).textContent = 'Custom — ' + file.name
      select.value = 'custom'
      self.custom_font = self.vga.char_pattern
    except Exception as error:
      el('vga-status').textContent = str(error)

  def render_vga(self):
    if self.vga is None or engine.memory is None:
      return
    ctx = self.vga_context
    scroll = engine.memory.via_1.read_a() & 15
    el("vga-scroll").textContent = f"{scroll:X}"
    for x,y,glyph in self.vga.changes(engine.memory.data, scroll):
      ctx.fillStyle = '#102b56'
      ctx.fillRect(x*40,y*40,40,40)
      for r,row in enumerate(glyph):
        for c,pixel in enumerate(row):
          if pixel:
            ctx.fillStyle = '#ff4b16'
            ctx.fillRect(x*40+c*5,y*40+r*5,5,5)
            ctx.fillStyle = '#d63c13'
            ctx.fillRect(x*40+c*5,y*40+r*5+4,5,1)

  def build_keypad(self):
    self.key_sources = {}
    labels = ('123A','456B','789C','*0#D')
    arrows = {'2':'↑','4':'←','5':'↓','6':'→'}
    el('keypad-keys').innerHTML = ''.join(
      f'<button type="button" id="key-{x}-{y}" class="keypad-key {"direction" if k in arrows else "special" if k in "ABCD*#" else ""}" aria-label="Key {k} {arrows.get(k, chr(32))}" aria-pressed="false">{arrows.get(k,k)}</button>'
      for x,row in enumerate(labels) for y,k in enumerate(row))
    def listen(node, name, fn):
      proxy = create_proxy(fn)
      self.proxies.append(proxy)
      node.addEventListener(name, proxy)
    def down(event,x,y):
      if event.button != 0: return
      event.preventDefault()
      event.currentTarget.setPointerCapture(event.pointerId)
      self.key_sources['pointer',event.pointerId] = (x,y)
      self.refresh_keys()
    def up(event):
      self.key_sources.pop(('pointer',event.pointerId),None)
      self.refresh_keys()
    for x in range(4):
      for y in range(4):
        node = el(f'key-{x}-{y}')
        listen(node,'pointerdown',lambda e,x=x,y=y: down(e,x,y))
        for name in ('pointerup','pointercancel','lostpointercapture'):
          listen(node,name,up)
        def key_down(e,x=x,y=y):
          if e.key in (' ','Enter') and e.shiftKey:
            e.preventDefault()
            self.key_sources['keyboard',e.code] = (x,y)
            self.refresh_keys()
        listen(node,'keydown',key_down)
    def key_up(e):
      if self.key_sources.pop(('keyboard',e.code),None) is not None:
        self.refresh_keys()
    def release_all(e):
      self.key_sources.clear()
      self.refresh_keys()
    def arrow_down(e):
      mapping = {'ArrowUp':(0,1), 'ArrowLeft':(1,0), 'ArrowDown':(1,1), 'ArrowRight':(1,2)}
      if e.key not in mapping: return
      if not el('coding-panel').hidden: return
      if str(e.target.tagName).upper() in ('INPUT','SELECT','TEXTAREA') or e.target.isContentEditable: return
      e.preventDefault()
      source = ('keyboard',e.code)
      if source not in self.key_sources:
        self.key_sources[source] = mapping[e.key]
        self.refresh_keys()
    listen(window,'keydown',arrow_down)
    listen(window,'keyup',key_up)
    listen(window,'blur',release_all)
    listen(document,'visibilitychange',lambda e: release_all(e) if document.hidden else None)

  def refresh_keys(self):
    active = set(self.key_sources.values())
    for x in range(4):
      for y in range(4):
        pressed = (x,y) in active
        engine.keypad_device.pressed[x][y] = pressed
        node = el(f'key-{x}-{y}')
        node.classList.toggle('pressed',pressed)
        node.setAttribute('aria-pressed',str(pressed).lower())
    engine.evaluate_keypad()
    if engine.memory is not None and self.timer is None:
      self.render(engine.get_state())

  def build_terminal_keyboard(self):
    pads = [
      [('Q',0x10),('W',0x20),('E',0x40),('R',0x80),
       ('A',0x11),('S',0x21),('D',0x41),('F',0x81),
       ('Z',0x12),('X',0x22),('C',0x42),('V',0x82),None,None,None,None],
      [('T',0x14),('Y',0x24),('U',0x44),('I',0x84),
       ('G',0x15),('H',0x25),('J',0x45),('K',0x85),
       ('B',0x16),('N',0x26),('M',0x46),None,(' ',0x17),None,None,None],
      [('O',0x18),('P',0x28),None,None,('L',0x19),None,None,('Enter',0x89),
       None,None,None,None,None,None,None,None],
      [('7',0x1c),('8',0x2c),('9',0x4c),None,
       ('4',0x1d),('5',0x2d),('6',0x4d),None,
       ('1',0x1e),('2',0x2e),('3',0x4e),None,('0',0x1f),None,None,None]
    ]
    mapping = dict(key for pad in pads for key in pad if key is not None)
    # Every physical switch has a scan code, even without a label.
    pads = [[key if key is not None else ('×', (1 << (4 + i % 4)) | (4 * group + i // 4))
             for i, key in enumerate(pad)] for group, pad in enumerate(pads)]
    codes = [c for pad in pads for _, c in pad]
    self.terminal_sources = {}
    def button(key):
      k,c = key
      label = 'Space' if k == ' ' else k
      extra = ' unused' if k == '×' else ''
      return f'<button type="button" class="terminal-key{extra}" id="terminal-{c:02x}" title="Scan code {c:02X}" aria-pressed="false">{label}</button>'
    el('terminal-keys').innerHTML = ''.join('<div class="terminal-pad">'+''.join(button(key) for key in pad)+'</div>' for pad in pads)
    def listen(node,event,fn):
      proxy = create_proxy(fn)
      self.proxies.append(proxy)
      node.addEventListener(event,proxy)
    def refresh():
      active = set(self.terminal_sources.values())
      for col in range(16):
        for row in range(4):
          engine.keyboard_device.pressed[col][row] = ((1 << (row+4)) | col) in active
      for c in codes:
        el(f'terminal-{c:02x}').classList.toggle('pressed',c in active)
        el(f'terminal-{c:02x}').setAttribute('aria-pressed',str(c in active).lower())
      engine.evaluate_keypad()
      if engine.memory is not None and self.timer is None:
        self.render(engine.get_state())
    def down(e,c):
      if e.button != 0: return
      e.preventDefault()
      e.currentTarget.setPointerCapture(e.pointerId)
      self.terminal_sources['pointer',e.pointerId] = c
      refresh()
    def up(e):
      self.terminal_sources.pop(('pointer',e.pointerId),None)
      refresh()
    for c in codes:
      node = el(f'terminal-{c:02x}')
      listen(node,'pointerdown',lambda e,c=c: down(e,c))
      for event in ('pointerup','pointercancel','lostpointercapture'):
        listen(node,event,up)
    def keydown(e):
      if not el('coding-panel').hidden: return
      if str(e.target.tagName).upper() in ('INPUT','SELECT','TEXTAREA') or e.target.isContentEditable: return
      if e.shiftKey and e.key in ('Enter', ' ') and str(e.target.id).startswith('key-'): return
      k = str(e.key)
      c = mapping.get(k.upper() if len(k)==1 else k)
      if c is None or e.ctrlKey or e.metaKey or e.altKey: return
      e.preventDefault()
      self.terminal_sources['key',e.code] = c
      refresh()
    def keyup(e):
      if self.terminal_sources.pop(('key',e.code),None) is not None: refresh()
    def clear(e):
      self.terminal_sources.clear()
      refresh()
    listen(window,'keydown',keydown)
    listen(window,'keyup',keyup)
    listen(window,'blur',clear)
    listen(document,'visibilitychange',lambda e: clear(e) if document.hidden else None)

  def bind(self,id,event,fn):
    proxy = create_proxy(lambda event: fn())
    self.proxies.append(proxy)
    el(id).addEventListener(event,proxy)

  def pause(self):
    if self.timer is not None:
      window.clearInterval(self.timer)
      self.timer = None
    el('run').textContent = '▶ Run'
    el('status').textContent = 'Paused'

  def toggle(self):
    if self.timer is not None:
      self.pause()
      self.render(engine.get_state())
    else:
      if self.mode == 'program':
        self.matrix_accumulator = 0
        self.started = self.last_time = perf_counter()
        self.executed = 0
        self.last_render = self.started
        self.credit = 0.0
        self.timer = window.setInterval(self.fast_tick, 4)
      else:
        self.timer = window.setInterval(self.tick,round(1000/int(el('speed').value)))
      el('run').textContent = 'Ⅱ Pause'
      el('status').textContent = 'Running'

  def switch_mode(self, mode):
    el('coding-panel').hidden = True
    el('machine-panel').hidden = False
    el('coding-mode').setAttribute('aria-pressed','false')
    self.pause()
    self.mode = mode
    self.matrix_accumulator = 0
    program = mode == 'program'
    el('speed-control').hidden = program
    if program:
      el('cpu').before(el('peripherals'))
    else:
      el('via-ports').after(el('peripherals'))
    el('actual').textContent = '—'
    el('sim-mode').setAttribute('aria-pressed',str(not program).lower())
    el('program-mode').setAttribute('aria-pressed',str(program).lower())
    self.render(engine.get_state())

  def open_coding(self):
    self.pause()
    el('machine-panel').hidden = True
    el('coding-panel').hidden = False
    for name in ('sim-mode','program-mode'):
      el(name).setAttribute('aria-pressed','false')
    el('coding-mode').setAttribute('aria-pressed','true')
    el('assembly-source').focus()

  async def upload_source(self, event):
    files = el('source-file').files
    if not files.length:
      return
    file = files.item(0)
    el('source-file').value = ''
    try:
      if file.size > 1048576:
        raise ValueError('Source file must be at most 1 MiB')
      source = await file.text()
      if '\x00' in source:
        raise ValueError('Expected a text assembly source file')
      editor = el('assembly-source')
      if editor.value and editor.value != source and not window.confirm('Replace the current assembly source? Save it first if needed.'):
        return
      editor.value = source
      self.source_filename = str(file.name)
      el('assembly-output').textContent = f'Opened {file.name}. Ready to assemble.'
      editor.focus()
    except Exception as error:
      el('assembly-output').textContent = f'Source upload failed: {error}'

  def save_bytes(self, image, filename):
    data = Uint8Array.new(to_js(list(image)))
    url = URL.createObjectURL(Blob.new(to_js([data])))
    link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    cleanup = create_proxy(lambda: URL.revokeObjectURL(url))
    self.proxies.append(cleanup)
    window.setTimeout(cleanup, 1000)

  def assemble_source(self, load=False, export=False):
    output = el('assembly-output')
    try:
      image, labels, used, extent, warnings = assemble(el('assembly-source').value)
      output.textContent = f'Assembly successful: {used}/2048 bytes written; ROM extent {extent} bytes.\n'
      output.textContent += 'Labels: ' + ', '.join(f'{k}={v:04X}' for k,v in labels.items()) + '\n'
      output.textContent += '\n'.join(f'{i:04X}: ' + image[i:min(i+16,extent)].hex(' ').upper() for i in range(0,extent,16))
      if warnings:
        output.textContent += '\nWarnings:\n' + '\n'.join(warnings)
      if export:
        self.save_bytes(image, 'assembled.bin')
      if load:
        if warnings:
          raise ValueError('Cannot load unsupported simulator instructions; binary export remains available.')
        self.pause()
        self.matrix_accumulator = 0
        state = engine.load_rom(image)
        self.uploaded_rom = image
        self.uploaded_name = 'assembled.bin'
        select = el('program')
        for i in range(int(select.options.length)-1,-1,-1):
          if select.options.item(i).value == '__uploaded__':
            select.remove(i)
        option = document.createElement('option')
        option.value = '__uploaded__'
        option.textContent = 'Custom assembly'
        select.appendChild(option)
        self.program = '__uploaded__'
        self.rom_filename = self.uploaded_name
        select.value = self.program
        select.title = 'Custom assembly'
        el('error').textContent = ''
        self.describe_program()
        self.switch_mode('program')
    except Exception as error:
      output.textContent = 'Assembly/load error: ' + str(error)

  def run_batch(self):
    try:
      now = perf_counter()
      self.credit = min(5000, self.credit + (now-self.last_time)*250000)
      self.last_time = now
      deadline = now + 0.008
      count = 0
      while self.credit >= 1 and perf_counter() < deadline:
        engine.step(snapshot=False)
        for x, row in enumerate(engine.screen):
          for y, value in enumerate(row):
            if value:
              self.matrix_accumulator |= 1 << (8*x+y)
        self.credit -= 1
        count += 1
      self.executed += count
      if perf_counter() - self.last_render >= 1/60:
        self.render(engine.get_state(), self.matrix_accumulator)
        self.matrix_accumulator = 0
        el('actual').textContent = f'{self.executed/max(perf_counter()-self.started,0.001)/1000:.1f} kHz'
        self.last_render = perf_counter()
    except Exception as error:
      self.pause()
      el('error').textContent = str(error)

  def describe_program(self):
    el("program-description").textContent = DESCRIPTIONS.get(self.program, "Uploaded ROM — original machine code." if self.program == "__uploaded__" else "Original development ROM; behavior depends on the program and selected peripherals.")

  def change_program(self):
    self.pause()
    self.matrix_accumulator = 0
    selected = el('program').value
    try:
      if selected == '__uploaded__':
        self.render(engine.load_rom(self.uploaded_rom))
        self.rom_filename = self.uploaded_name
      else:
        self.render(engine.init(dict(PROGRAMS)[selected]))
        self.rom_filename = dict(PROGRAMS)[selected].rsplit('/', 1)[-1].rsplit('.', 1)[0] + '.bin'
      self.program = selected
      self.describe_program()
      el('program').title = el('program').selectedOptions.item(0).textContent
      el('actual').textContent = '—' 
      el('error').textContent = ''
    except Exception as error:
      el('program').value = self.program
      el('error').textContent = f'Could not load {selected}: {error}'

  async def upload_rom(self, event):
    files = el('rom-file').files
    if not files.length:
      return
    file = files.item(0)
    el('rom-file').value = ''
    try:
      if file.name.lower().endswith('.py'):
        if not 1 <= file.size <= 131072:
          raise ValueError('Python ROM file must be at most 128 KiB')
        image = parse_python_rom(await file.text())
      elif file.name.lower().endswith(('.bin', '.rom')):
        if not 1 <= file.size <= 2048:
          raise ValueError('Binary must contain 1–2048 bytes')
        image = bytes(Uint8Array.new(await file.arrayBuffer()).to_py()).ljust(2048, b"\x00")
      else:
        raise ValueError('Select a .py, .bin or .rom file')
      self.pause()
      self.matrix_accumulator = 0
      self.render(engine.load_rom(image))
      self.uploaded_rom = image
      self.uploaded_name = file.name.rsplit('.',1)[0] + '.bin'
      select = el('program')
      for i in range(int(select.options.length)-1, -1, -1):
        if select.options.item(i).value == '__uploaded__':
          select.remove(i)
      option = document.createElement('option')
      option.value = '__uploaded__'
      option.textContent = str(file.name) + ' (uploaded)'
      select.appendChild(option)
      self.program = '__uploaded__'
      self.describe_program()
      self.rom_filename = self.uploaded_name
      el('program').value = self.program
      el('program').title = str(file.name)
      el('actual').textContent = '—'
      el('error').textContent = ''
    except Exception as error:
      el('error').textContent = f'Upload failed: {error}'

  def download_rom(self):
    try:
      data = Uint8Array.new(to_js(list(engine.export_rom())))
      blob = Blob.new(to_js([data]))
      url = URL.createObjectURL(blob)
      link = document.createElement('a')
      link.href = url
      link.download = self.rom_filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      cleanup = create_proxy(lambda: URL.revokeObjectURL(url))
      self.proxies.append(cleanup)
      window.setTimeout(cleanup, 1000)
    except Exception as error:
      el('error').textContent = f'Download failed: {error}'

  def speed(self):
    el('hz').textContent = el('speed').value+' Hz'
    if self.timer is not None:
      self.pause()
      self.toggle()

  def action(self,fn,pause=True):
    if pause:
      self.pause()
      self.matrix_accumulator = 0
      el('actual').textContent = '—'
    try:
      self.render(fn())
      el('error').textContent = ''
    except Exception as error:
      self.pause()
      el('error').textContent = str(error)

  def update_signals(self,signals):
    for i,bank in enumerate(ROMS):
      for j,signal in enumerate(bank):
        node = el(f'signal-{i}-{j}')
        node.classList.toggle('active',signal in signals)
        node.firstElementChild.classList.toggle('on',signal in signals)
    known = {s for bank in ROMS for s in bank}
    el('extra').textContent = ', '.join(sorted(signals-known))

  def follow(self):
    el('memaddr').value = ''
    self.memory_view()

  def memory_view(self):
    from html import escape
    try:
      text = el('memaddr').value.strip()
      address = int(text,16) if text else self.address
      if not 0 <= address < len(engine.memory.data): raise ValueError()
    except ValueError:
      el('memdump').textContent = 'Enter a valid hexadecimal memory address.'
      return
    start = address & ~15
    rows = []
    for base in range(start,min(start+64,len(engine.memory.data)),16):
      cells = []
      for i in range(base,min(base+16,len(engine.memory.data))):
        value = f'{engine.memory.peek(i):02X}'
        cells.append(f'<mark>{value}</mark>' if i == self.address else value)
      rows.append(f'{base:04X}  '+ ' '.join(cells))
    el('memdump').innerHTML = '\n'.join(rows)

  def render_datapath(self,r,f,current,signals,addr):
    op = next((v for v in ('SHL','ADD','OR','AND') if v in signals),None)
    wc = 'WC' in signals
    sub = 'SUB' in signals
    carry = int(bool(f['C']))
    result = None
    if op == 'SHL':
      result,_ = engine.alu.shr_op(r['A'],carry,wc)
      label = 'ROR' if wc else 'SHR'
    elif op == 'ADD':
      result,_ = engine.alu.add_op(r['A'],r['B'],carry,wc,sub)
      label = ('SBC' if wc else 'SUB') if sub else ('ADC' if wc else 'ADD')
    elif op in ('OR','AND'):
      result = r['A'] | r['B'] if op == 'OR' else r['A'] & r['B']
      label = op
    else:
      label = 'Idle'
    for key,value in [('a',f"{r['A']:02X}"),('b',f"{r['B']:02X}"),('cin',str(carry)),('op',label),('result','—' if result is None else f'{result:02X}'),('cout',str(current.get('carry_bus',0)))]:
      el('alu-'+key).textContent = value
    device = 'VIA 1' if addr & 0xfff0 == 0xfee0 else 'VIA 2' if addr & 0xfff0 == 0xfef0 else 'ROM' if addr < 0x0800 else 'RAM'
    sources = ['ALU'] if op else []
    driver = next((name for name,signal in [('PCL','PCL OUT'),('PCH','PCH OUT'),('Flags','F OUT'),('X','X OUT'),('B','B OUT'),('A','A OUT')] if signal in signals),None)
    if driver: sources.append(driver)
    if 'OE' in signals: sources.append(device)
    sinks = []
    target = next((name for name,signal in [('X','X SET'),('A','A SET'),('B','B SET'),('IR','IR SET'),('MARH','MARH SET'),('MARL','MARL SET'),(device,'WE'),('PCH','PCH SET'),('PCL','PCL SET')] if signal in signals),None)
    if target in ('PCH','PCL'):
      take = 'U JMP' in signals or any(flag+' JMP' in signals and bool(f[flag]) != ('N JMP' in signals) for flag in ('Z','C','S'))
      if not take: target = None
    if target and target != 'ROM': sinks.append(target)
    if 'SZ SET' in signals: sinks.append('Flags')
    for i,name in enumerate(('A','B','X','Flags','PCH','PCL','ALU','IR','MARH','MARL','ROM','RAM','VIA 1','VIA 2')):
      node = el(f'tap-{i}')
      node.classList.toggle('driving',name in sources)
      node.classList.toggle('receiving',name in sinks)
      node.lastElementChild.textContent = '↓' if name in sources else '↑' if name in sinks else '·'
    el('bus-source').textContent = 'Driver: '+(' + '.join(sources) if sources else 'None (undriven)')
    el('bus-destination').textContent = 'Receivers: '+(', '.join(sinks) if sinks else 'None')
    el('data-bus').parentElement.classList.toggle('driven',bool(sources))

  def render_address(self,r,current,signals,addr):
    source = next((name for name in ('PC','MAR','SP') if name+' OUT' in signals),None)
    indexed = 'X OFF' in signals
    base = current.get('address_bus',0)
    offset = current.get('offset_bus',0)
    active = bool(source or indexed or 'OE' in signals or 'WE' in signals)
    device = 2 if addr & 0xfff0 == 0xfee0 else 3 if addr & 0xfff0 == 0xfef0 else 0 if addr < 0x0800 else 1
    access = 'Read' if 'OE' in signals else 'Write' if 'WE' in signals else 'No access'
    if device == 0 and access == 'Write': access = 'Write ignored (ROM)'
    for name in ('PC','MAR','SP'):
      node = el('addr-'+name.lower())
      node.classList.toggle('driving',name == source)
      node.lastElementChild.textContent = '↓' if name == source else '·'
    el('addr-source').textContent = 'SP: FF00 + %02X' % r['SP'] if source == 'SP' else 'Driver: '+(source or 'None (undriven)')
    el('addr-base').textContent = f'{base:04X}'
    el('addr-offset').textContent = f'{offset:04X}'
    el('addr-equation').textContent = f'{base:04X} + {offset:04X} = {addr:04X}'
    for id,on in [('addr-trunk',bool(source)),('addr-base-wire',bool(source)),('addr-x-wire',indexed),('addr-result-wire',active),('addr-final-trunk',active)]:
      el(id).classList.toggle('address-active',on)
    el('addr-target').textContent = ('ROM','RAM','VIA 1','VIA 2')[device] if active else 'Idle'
    el('addr-access').textContent = access + (' · X OFF asserted' if indexed else ' · X offset disabled')
    for i in range(4):
      node = el(f'addr-device-{i}')
      selected = active and i == device
      node.classList.toggle('receiving',selected)
      node.firstElementChild.textContent = '↓' if selected else '·'

  def render(self,state, accumulated=None):
    self.render_vga()
    for x, row in enumerate(state['screen']):
      for y, value in enumerate(row):
        lit = bool(value) if accumulated is None else bool(accumulated & (1 << (8*x+y)))
        self.pixel_nodes[x][y].classList.toggle('on', lit)
    el('program-cycles').textContent = str(state['cycle'])
    r = state['registers']
    f = state['flags']
    last = state['last_cycle'] or {}
    current = state['current'] or {}
    signals = set(current.get('microcode',[]))
    values = {name:r[name] for name in ('A','B','X','SP','IR')}
    values.update({'MARH':r['MAR']>>8,'MARL':r['MAR']&255,
      'PCH':r['PC']>>8,'PCL':r['PC']&255,
      'Flags':(int(bool(f['Z']))<<2)|(int(bool(f['S']))<<1)|int(bool(f['C'])),
      'Step':state['t_step'],'Data bus':current.get('data_bus',0),
      'Intermediate address':current.get('address_bus',0),'Final address':current.get('final_address',0)})
    addr = values['Final address']
    values['Memory'] = engine.memory.peek(addr) if current and 0<=addr<len(engine.memory.data) else 0
    activity = {}
    def mark(names, mode):
      for name in names: activity[name] = mode
    for name in ('A','B','X','SP','IR','MARH','MARL','PCH','PCL'):
      if name+' OUT' in signals: mark([name],'out')
      if name+' SET' in signals: mark([name],'set')
      if {name+' INC',name+' DEC'}&signals: mark([name],'count')
    if 'PC OUT' in signals: mark(['PCH','PCL'],'out')
    if 'MAR OUT' in signals: mark(['MARH','MARL'],'out')
    if 'X OFF' in signals: mark(['X'],'out')
    if 'F OUT' in signals: mark(['Flags'],'out')
    if {'SHL','ADD','AND','OR'}&signals: mark(['A'],'out')
    if {'ADD','AND','OR'}&signals: mark(['B'],'out')
    if {'C SET','SZ SET','F CLEAR'}&signals: mark(['Flags'],'set')
    if 'PC INC' in signals: mark(['PCH','PCL'],'count')
    if 'MAR INC' in signals: mark(['MARH','MARL'],'count')
    if {'PC OUT','MAR OUT','SP OUT','X OFF','OE','WE'}&signals:
      mark(['Intermediate address','Final address'],'out')
    if {'OE','SHL','ADD','AND','OR','A OUT','B OUT','X OUT','F OUT','PCH OUT','PCL OUT'}&signals:
      mark(['Data bus'],'out')
    if 'OE' in signals: mark(['Memory'],'out')
    if 'WE' in signals: mark(['Memory'],'set')
    for number, via in ((1,engine.memory.via_1),(2,engine.memory.via_2)):
      for label, offset in (('Port A',1),('Port B',0)):
        name = f'VIA {number} {label}'
        values[name] = via.peek(offset)
        base = 0xfee0 if number == 1 else 0xfef0
        if (addr & 0xfff0) == base and (addr & 3) == offset:
          if 'OE' in signals: mark([name],'out')
          if 'WE' in signals: mark([name],'set')
    for name,widget in self.regs.items():
      widget.set_value(values[name])
      widget.set_activity(activity.get(name,'idle'))
    self.render_datapath(r, f, current, signals, addr)
    self.render_address(r, current, signals, addr)
    self.update_signals(signals)
    el('decoded').textContent = (f"{state['instruction_address']:04X}: {state['instruction']}" if state['instruction'] is not None else 'Not fetched yet')
    preview = state.get('preview')
    el('preview').textContent = f"{preview['address']:04X}: {preview['text']}" if preview else 'Available at next T0'
    executed = '—' if not last else f"T{last['t_step']}"
    el("detail").textContent = f"Cycles: {state['cycle']} · Last: {executed} · Active: T{state['t_step']}"
    self.address = addr
    self.memory_view()


try:
  simulator = Simulator()
except Exception as error:
  el('status').textContent = 'Startup failed'
  el('error').textContent = str(error)
  raise
