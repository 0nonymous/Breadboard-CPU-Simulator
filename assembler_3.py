# this is the current instruction set for the cpu
instructions = {
    'lda $': 0x00,
    'lda @': 0x01,
    'lda #': 0x02,
    'lda &': 0x03,
    'ldx $': 0x04,
    'ldx @': 0x05,
    'ldx #': 0x06,
    'ldx &': 0x07,
    'inx  ': 0x08,
    'dex  ': 0x09,
    'txa  ': 0x0a,
    'tax  ': 0x0b,
    'add $': 0x0c,
    'add @': 0x0d,
    'add #': 0x0e,
    'add &': 0x0f,
    'sub $': 0x10,
    'sub @': 0x11,
    'sub #': 0x12,
    'sub &': 0x13,
    'adc $': 0x14,
    'adc @': 0x15,
    'adc #': 0x16,
    'adc &': 0x17,
    'sbc $': 0x18,
    'sbc @': 0x19,
    'sbc #': 0x1a,
    'sbc &': 0x1b,
    'and $': 0x1c,
    'and @': 0x1d,
    'and #': 0x1e,
    'and &': 0x1f,
    'orr $': 0x20,
    'orr @': 0x21,
    'orr #': 0x22,
    'orr &': 0x23,
    'shr  ': 0x24,
    'shl  ': 0x25,
    'ror  ': 0x26,
    'rol  ': 0x27,
    'sta @': 0x28,
    'sta #': 0x29,
    'sta &': 0x2a,
    'stx @': 0x2b,
    'stx #': 0x2c,
    'stx &': 0x2d,
    'pla  ': 0x2e,
    'pha  ': 0x2f,
    'plx  ': 0x30,
    'phx  ': 0x31,
    'plf  ': 0x32,
    'phf  ': 0x33,
    'xla  ': 0x34,
    'xlx  ': 0x35,
    'jsr @': 0x36,
    'rsr  ': 0x37,
    'clf  ': 0x38,
    'msk  ': 0x39,
    'umk  ': 0x3a,
    'jmp @': 0x3b,
    'beq @': 0x3c,
    'bne @': 0x3d,
    'bmi @': 0x3e,
    'bpl @': 0x3f,
    'bcs @': 0x40,
    'bcc @': 0x41,
    'ila  ': 0x42,
    'ilx  ': 0x43,
    'isa  ': 0x44,
    'isx  ': 0x45,
}


# Browser adaptation: pure two-pass assembler, no filesystem dependency.
import re

ROM_SIZE = 2048

def assemble(source):
    labels, records = {}, []
    pc = 0
    ended = False
    for number, raw in enumerate(source.splitlines(), 1):
        line = raw.split(';', 1)[0].strip()
        if not line:
            continue
        def fail(message):
            raise ValueError(f"Line {number}: {message}")
        if ':' in line:
            label, line = (part.strip() for part in line.split(':', 1))
            if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', label) or label in labels:
                fail('Invalid or duplicate label: ' + label)
            labels[label] = pc
            if not line:
                continue
        match = re.fullmatch(r'([A-Za-z]{3})(?:\s*([$@#&])\s*(\S+))?', line)
        if not match:
            fail('Invalid instruction syntax')
        mnemonic, mode, operand = match.groups()
        mnemonic = mnemonic.lower()
        if mnemonic == 'end' and mode is None:
            ended = True
            break
        if mnemonic == 'org' and mode == '@':
            if not re.fullmatch(r'[0-9a-fA-F]{1,4}', operand):
                fail('Invalid origin')
            pc = int(operand, 16)
            if pc >= ROM_SIZE:
                fail('Origin outside ROM')
            continue
        key = mnemonic + ' ' + (mode or ' ')
        if key == 'byt $':
            size = 1
        elif key in instructions:
            size = 1 if mode is None else 2 if mode == '$' else 3
        else:
            fail('Unknown instruction: ' + line)
        if pc + size > ROM_SIZE:
            fail('Program exceeds 2048-byte ROM')
        records.append((number, pc, key, operand, size))
        pc += size
    if not records:
        raise ValueError('No bytes to assemble')
    image = bytearray(ROM_SIZE)
    occupied = set()
    warnings = []
    for number, pc, key, operand, size in records:
        data = [] if key == 'byt $' else [instructions[key]]
        if data and data[0] >= 0x42:
            warnings.append(f'Line {number}: {key.strip()} is not implemented in the MK1 simulator microcode.')
        if operand is not None:
            width = 1 if key[-1] == '$' else 2
            if width == 2 and operand in labels:
                value = labels[operand]
            elif re.fullmatch(r'[0-9a-fA-F]{1,' + str(width*2) + '}', operand):
                value = int(operand, 16)
            else:
                raise ValueError(f'Line {number}: Invalid hexadecimal operand or undefined label: {operand}')
            if not 0 <= value < 256**width:
                raise ValueError(f'Line {number}: Operand out of range')
            data.extend(value.to_bytes(width, 'little'))
        if any(i in occupied for i in range(pc, pc+size)):
            raise ValueError(f'Line {number}: Overlapping ROM writes')
        image[pc:pc+size] = bytes(data)
        occupied.update(range(pc, pc+size))
    return bytes(image), labels, len(occupied), max(occupied)+1, warnings
