from pyscript import document, window
from pyodide.ffi import create_proxy
import engine_via as engine
from time import perf_counter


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
    self.regs = {}
    self.proxies = []
    self.timer = None
    self.mode = "simulation"
    self.address = 0
    self.program = "assembled_jsr"
    def reg(name, width=8, vertical=False, labels=None):
      widget = Register(name,width,vertical,labels)
      self.regs[name] = widget
      return widget.html
    left = reg('B')+reg('A')+reg('Flags',3,labels=['C','S','Z'])
    left += '<div class="info"><small>LAST FETCHED (IR)</small><br><strong id="decoded">—</strong><hr><small>NEXT INSTRUCTION (PC PREVIEW)</small><br><strong id="preview">—</strong><div id="detail"></div></div>'
    bus = reg('Data bus')
    middle = ''.join(reg(n) for n in ('MARH','MARL','PCH','PCL','SP','X'))
    vertical = reg('IR',8,True)+reg('Step',3,True)
    wide = reg('Intermediate address',16)+reg('Final address',16)+reg('Memory')
    wide += '<div class="memory"><label>Memory viewer <input id="memaddr" placeholder="Auto (hex)"><button id="follow">Follow bus</button></label><pre id="memdump"></pre></div>'
    banks = '<h2>Microcode / Control signals</h2>'
    for i in (1,3,0,2,5,4):
      banks += f'<section class="bank"><h3>ROM {i}</h3>'
      for j,signal in enumerate(ROMS[i]):
        banks += f'<div class="signal" id="signal-{i}-{j}"><i class="led"></i>{signal or "—"}</div>'
      banks += '</section>'
    banks += '<div id="extra"></div>'
    el('cpu').innerHTML = f'<section class="core"><div class="stack left">{left}</div><div class="bus">{bus}</div><div class="stack">{middle}</div><div class="stack">{vertical}</div><div class="stack wide">{wide}</div></section><aside class="roms">{banks}</aside>'
    panels = []
    for number, base in ((1,0xfee0),(2,0xfef0)):
      rows = ''.join(reg(f'VIA {number} {label}') for label in ('Port A','DDRA','Port B','DDRB'))
      panels.append(f'<section class="via-card"><h3>VIA {number} · {base:04X}</h3>{rows}</section>')
    el('via-ports').innerHTML = '<h2>VIA ports</h2><p>Port LEDs show resolved pin values; DDR LEDs indicate output (1) or input (0).</p><div class="via-grid">'+''.join(panels)+'</div>'
    self.tick = create_proxy(lambda: self.action(engine.step, False))
    for id, fn in [('run',self.toggle),('step',lambda: self.action(engine.step)),('instruction',lambda: self.action(engine.step_instruction)),('reset',lambda: self.action(engine.reset)),('follow',self.follow)]:
      self.bind(id,'click',fn)
    self.fast_tick = create_proxy(self.run_batch)
    self.bind('sim-mode','click',lambda: self.switch_mode('simulation'))
    self.bind('program-mode','click',lambda: self.switch_mode('program'))
    self.bind('speed','input',self.speed)
    self.bind('program','change',self.change_program)
    self.bind('memaddr','input',self.memory_view)
    self.render(engine.init())
    for id in ('run','step','instruction','reset','program','sim-mode','program-mode'):
      el(id).disabled = False
    el('status').textContent = 'Paused'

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
    if mode == self.mode: return
    self.pause()
    self.mode = mode
    program = mode == 'program'
    el('speed-control').hidden = program
    el('actual').textContent = '—'
    el('program-panel').hidden = not program
    el('sim-mode').setAttribute('aria-pressed',str(not program).lower())
    el('program-mode').setAttribute('aria-pressed',str(program).lower())
    self.render(engine.get_state())

  def run_batch(self):
    try:
      now = perf_counter()
      self.credit = min(5000, self.credit + (now-self.last_time)*250000)
      self.last_time = now
      deadline = now + 0.008
      count = 0
      while self.credit >= 1 and perf_counter() < deadline:
        engine.step(snapshot=False)
        self.credit -= 1
        count += 1
      self.executed += count
      if perf_counter() - self.last_render >= 1/60:
        self.render(engine.get_state())
        el('actual').textContent = f'{self.executed/max(perf_counter()-self.started,0.001)/1000:.1f} kHz'
        self.last_render = perf_counter()
    except Exception as error:
      self.pause()
      el('error').textContent = str(error)

  def change_program(self):
    self.pause()
    selected = el('program').value
    try:
      self.render(engine.init(selected))
      self.program = selected
      el('error').textContent = ''
    except Exception as error:
      el('program').value = self.program
      el('error').textContent = f'Could not load {selected}.py: {error}'

  def speed(self):
    el('hz').textContent = el('speed').value+' Hz'
    if self.timer is not None:
      self.pause()
      self.toggle()

  def action(self,fn,pause=True):
    if pause:
      self.pause()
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

  def render(self,state):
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
      for label, offset in (('Port A',1),('DDRA',3),('Port B',0),('DDRB',2)):
        name = f'VIA {number} {label}'
        values[name] = via.peek(offset)
        base = 0xfee0 if number == 1 else 0xfef0
        if (addr & 0xfff0) == base and (addr & 3) == offset:
          if 'OE' in signals: mark([name],'out')
          if 'WE' in signals: mark([name],'set')
    for name,widget in self.regs.items():
      widget.set_value(values[name])
      widget.set_activity(activity.get(name,'idle'))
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
