#!/usr/bin/env python3

"""Check the Rattle frame, Query, Bind, DataRow, backend, frontend, typed and consumer catalogs without rewriting them."""

from difflib import unified_diff
from pathlib import Path
from struct import pack, unpack

LIMIT = 1 << 20

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "pg_wire" / "src" / "tests.rt"

BEGIN = "    // BEGIN VECTORS"
END = "    // END VECTORS"


def literal(raw):
    return 'b"' + "".join(
        chr(b) if 32 <= b < 127 and b not in (34, 92)
        else f"\\x{b:02x}"
        for b in raw
    ) + '"'


def scan(raw, cap):
    """Read a signed PostgreSQL length and count missing body bytes."""
    if len(raw) < 5:
        return f"Need({5 - len(raw)})"

    n, = unpack(">i", raw[1:5])

    if not 4 <= n <= min(cap, LIMIT):
        return "Bad"

    missing = (n - 4) - len(raw[5:])

    if missing > 0:
        return f"Need({missing})"

    return f"Whole({raw[0]}, {len(raw) + missing})"


def encode(sql, cap, short=False):
    """Form a Query using Python's signed network-order packing."""
    body = sql + b"\0"
    n = 4 + len(body)

    if n > min(cap, LIMIT):
        return "Err(EncodeError::TooLong)"

    if b"\0" in sql:
        return f"Err(EncodeError::EmbeddedNul({sql.index(0)}))"

    wire = b"Q" + pack(">i", n) + body

    # run_case reconstructs the full repeated payload and terminator.
    return f"Ok({literal(wire[:5] if short else wire)})"


def catalog():
    z = b"Z" + pack(">i", 5) + b"I"

    frames = [(z[:i], 5) for i in range(len(z) + 1)]
    frames += [(z + z, 5), (z[:4], 0), (z, 4)]

    # Construct raw headers as unsigned bit patterns so that the
    # signed reader is also exercised on negative lengths.
    frames += [
        (tag + pack(">I", n) + rest, cap)
        for tag, n, rest, cap in [
            (b"2", 4, b"", 4),
            (b"2", 4, b"", 3),
            (b"\xff", 4, b"", 4),
            (b"D", 0, b"", 5),
            (b"D", 3, b"", 5),
            (b"D", 6, b"", 5),
            (b"D", 256, b"", 256),
            (b"D", 256, b"ab", 256),
            (b"D", LIMIT, b"", LIMIT + 1),
            (b"D", LIMIT + 1, b"", LIMIT + 1),
            (b"D", 1 << 31, b"", 0xffffffff),
            (b"D", 0xffffffff, b"", 0xffffffff),
        ]
    ]

    for raw, cap in frames:
        yield f"    frame_case({literal(raw)}, {cap}, Scan::{scan(raw, cap)});"

    for sql, cap in [
        (b"", 4),
        (b"", 5),
        (b"select 1", 13),
        (b"select 1", 12),
        (b"\xc3\xa9", 7),
        (b"\xff", 6),
        (b"x\0y\0", 9),
        (b"\0", 6),
        (b"x\0", 7),
        (b"select 1\0select 2", 22),
        (b"\0", 5),
        (b"a\r\n", 8),
    ]:
        yield f"    query_case({literal(sql)}, {cap}, {encode(sql, cap)});"

    for count, cap in [
        (251, 256),
        (LIMIT - 5, LIMIT + 1),
        (LIMIT - 4, LIMIT + 1),
    ]:
        want = encode(b"x" * count, cap, short=True)
        yield f"    run_case({count}, {cap}, {want});"


def bind_want(p, s, args, cap, run=b''):
    if len(args) > 65535:
        return 'Err(BindError::TooManyParams)'
    values = pack('>H', len(args)) + b''.join(
        pack('>i', -1) if x is None else pack('>i', len(x)) + x
        for x in args
    )
    zero = pack('>H', 0)
    body = p + b'\0' + s + b'\0' + zero + values + zero
    n = 4 + len(body)
    if n > min(cap, LIMIT):
        return 'Err(BindError::TooLarge)'
    for name, raw in [('Portal', p), ('Statement', s)]:
        if 0 in raw:
            return f'Err(BindError::{name}Nul({raw.index(0)}))'
    wire = b'B' + pack('>i', n) + body
    if run:
        if not wire.endswith(run + zero):
            raise ValueError('Invalid compressed Bind fixture')
        wire = wire[:-len(run) - 2]
    return f'Ok({literal(wire)})'


def bind_catalog():
    mixed = [b'1', None, b'', b'a\0b']
    for p, s, args, cap in [
        (b'', b'', [], 12), (b'', b'', [], 11), (b'', b'', [], 1),
        (b'', b'q', [None], 17), (b'', b'q', [b''], 17),
        (b'xy', b's', mixed, 35), (b'xy', b's', mixed, 34),
        (b'p', b'', [b'ab'], 19), (b'', b'', [b'ab'], 7),
        (b'a\0b\0', b'\0', [], 30), (b'', b'xy\0\0', [], 20),
        (b'\0', b'', [], 13), (b'p', b'\0', [], 14),
        (b'\0', b'', [], 12),
    ]:
        items = ', '.join('None' if x is None else f'val({literal(x)})' for x in args)
        want = bind_want(p, s, args, cap)
        yield f'    check({literal(p)}, {literal(s)}, &[{items}], {cap}, {want});'
    for n, cap in [(65535, 262152), (65535, 262151), (65536, LIMIT), (65536, 0)]:
        want = bind_want(b'', b'', [None] * n, cap, b'\xff' * (4 * n))
        yield f'    many({n}, {cap}, {want});'
    for n in [256, LIMIT - 16, LIMIT - 15, LIMIT - 5]:
        run = b'x' * n
        want = bind_want(b'', b'', [run], LIMIT + 1, run)
        yield f'    long_value({n}, {LIMIT + 1}, {want});'


def row_decode(body, limit):
    if len(body) > LIMIT:
        return 'BodyLimit(1048576)'
    if len(body) < 2:
        return 'ShortCount(0)'
    count, = unpack('>H', body[:2])
    if count > limit:
        return 'ColumnLimit(0)'
    pos = 2
    result = []
    for _ in range(count):
        start = pos
        if len(body) - pos < 4:
            return f'ShortLength({start})'
        n, = unpack('>i', body[pos:pos + 4])
        pos += 4
        if n == -1:
            result.append(None)
        elif n < 0:
            return f'NegativeLength({start})'
        elif n > len(body) - pos:
            return f'ShortValue({start})'
        else:
            result.append(body[pos:pos + n])
            pos += n
    if pos != len(body):
        return f'Trailing({pos})'
    return result


def row_catalog():
    null = pack('>i', -1)
    empty = pack('>i', 0)
    one = pack('>H', 1)
    two = pack('>H', 2)
    abc = pack('>i', 3) + b'a\0b'
    mixed = pack('>H', 4) + null + empty + abc + pack('>i', 1) + b'Z'
    for body, limit in [
        (b'', 0), (b'\0', 1), (b'\0\0', 0), (b'\0\0X', 0),
        (one + null, 1), (one + empty, 1), (one + abc, 1),
        (mixed, 4), (mixed, 3), (two + empty + null, 65536),
        (one, 0), (one, 1), (one + b'\xff' * 3, 1),
        (one + pack('>i', -2), 1), (one + pack('>i', -2147483648), 1),
        (one + pack('>i', 2147483647), 1), (one + abc[:-1], 1),
        (one + null + b'X', 1), (one + abc + empty, 1),
        (two + null, 2), (two + abc + b'\0', 2),
        (two + abc + pack('>i', -2), 2), (two + abc + abc[:-1], 2),
        (mixed + b'X', 4), (b'\xff\xff', 65535),
    ]:
        got = row_decode(body, limit)
        if isinstance(got, str):
            yield f'    bad({literal(body)}, {limit}, RowError::{got});'
        else:
            items = ', '.join('None' if x is None else f'val({literal(x)})' for x in got)
            yield f'    good({literal(body)}, {limit}, &[{items}]);'
    for limit in [65534, 65535]:
        head = pack('>H', 65535)
        got = row_decode(head + null * 65535, limit)
        if got == [None] * 65535:
            want = 'None'
        elif isinstance(got, str):
            want = f'Some(RowError::{got})'
        else:
            raise ValueError('Unexpected wide row')
        yield f'    many({literal(head)}, {limit}, {want});'
    for n in [256, LIMIT - 6, LIMIT - 5]:
        head = one + pack('>i', n)
        run = b'x' * n
        got = row_decode(head + run, 1)
        if got == [run]:
            want = 'None'
        elif isinstance(got, str):
            want = f'Some(RowError::{got})'
        else:
            raise ValueError('Unexpected long row')
        yield f'    long_value({literal(head)}, {n}, {want});'


def backend_catalog():
    def err(name, offset=0):
        return f'Err(BackendError::{name}({offset}))'

    states = {73: 'Idle', 84: 'InTransaction', 69: 'Failed'}
    for b in [b'', b'I', b'T', b'E', b'X', b'\0', b'IT', b'X\0']:
        if not b:
            want = err('MissingStatus')
        elif len(b) != 1:
            want = err('ExtraBytes', 1)
        elif b[0] in states:
            want = f'Ok(Transaction::{states[b[0]]})'
        else:
            want = err('InvalidStatus')
        yield f'    ready({literal(b)}, {want});'

    tags = {49: 'ParseComplete', 50: 'BindComplete', 51: 'CloseComplete',
            110: 'NoData', 73: 'EmptyQueryResponse', 115: 'PortalSuspended'}
    for tag in b'123nIsZ':
        for b in [b'', b'X']:
            if b:
                want = err('ExtraBytes')
            elif tag in tags:
                want = f'Ok(Ack::{tags[tag]})'
            else:
                want = err('UnknownAck')
            yield f'    ack({tag}, {literal(b)}, {want});'

    for b in [b'', b'\0', b'SELECT 2\0', b'UPDATE 1', b'X\0Y', b'\0\0']:
        tag, sep, tail = b.partition(b'\0')
        want = (err('Unterminated') if not sep else
                err('ExtraBytes', len(tag) + 1) if tail else f'Ok({literal(tag)})')
        yield f'    command({literal(b)}, {want});'

    for b, limit in [
        (b'', 2), (b'\0', 1), (b'\0X', 1), (b'Mx', 1), (b'Mx\0', 1),
        (b'Mx\0\0X', 1), (b'Mx\0Cxx', 2), (b'Mx\0Cxx\0\0', 1),
        (b'M\0\0', 0), (b'M\0\0', 1), (b'?\xff\0\0', 1),
        (b'SERROR\0VERROR\0C22012\0Mbad\0\0', 4),
        (b'Mok\0?more\0SNOTICE\0\0', 3),
        (b'Mfirst\0Mlast\0C12345\0C54321\0\0', 4),
    ]:
        pos, items = 0, []
        while True:
            if pos == len(b):
                want = err('MissingTerminator', pos)
                break
            k = b[pos]
            if k == 0:
                if pos + 1 != len(b):
                    want = err('ExtraBytes', pos + 1)
                elif not items:
                    want = err('EmptyFields')
                else:
                    pairs = ', '.join(f'({c}, val({literal(v)}))' for c, v in items)
                    hits = [next((v for c, v in items if c == key), None) for key in b'SVCM']
                    known = ', '.join('None' if v is None else f'Some(val({literal(v)}))' for v in hits)
                    want = f'Ok((&[{pairs}], &[{known}]))'
                break
            if len(items) == limit:
                want = err('TooManyFields', pos)
                break
            end = b.find(b'\0', pos + 1)
            if end < 0:
                want = err('Unterminated', pos + 1)
                break
            items.append((k, b[pos + 1:end]))
            pos = end + 1
        yield f'    diag({literal(b)}, {limit}, {want});'

    layout = '>IhIhiH'
    a = b'id\0' + pack(layout, 42, 3, 23, 4, -1, 0)
    z = b'\0' + pack(layout, 4294967295, -2, 25, -1, -9, 1)
    one, two = pack('>H', 1), pack('>H', 2)
    for b, cap in [
        (b'', 0), (b'\0', 1), (b'\0\0', 0), (b'\0\0X', 0),
        (one + a, 0), (one + a, 1), (two + a + z, 2),
        (one + b'name', 1), (one + a[:-1], 1),
        (one + a[:-1] + b'\2', 1), (one + z[:-2] + b'\1\0', 1),
        (one + a + b'X', 1), (two + a, 2), (two + a + z[:-1], 2),
        (two + a + z[:-2] + b'\xff\xff', 2), (b'\xff\xff', 65534),
    ]:
        if len(b) < 2:
            want = err('MissingCount')
        elif int.from_bytes(b[:2], 'big') > cap:
            want = err('TooManyFields')
        else:
            pos, cols = 2, []
            for _ in range(int.from_bytes(b[:2], 'big')):
                end = b.find(b'\0', pos)
                if end < 0:
                    want = err('Unterminated', pos)
                    break
                name, pos = b[pos:end], end + 1
                if len(b) - pos < 18:
                    want = err('ShortMetadata', pos)
                    break
                t, att, oid, size, mod, fmt = unpack(layout, b[pos:pos+18])
                if fmt not in (0, 1):
                    want = err('BadFormat', pos + 16)
                    break
                cols.append(f'col({literal(name)}, {t}, {att}, {oid}, {size}, {mod}, {fmt})')
                pos += 18
            else:
                want = 'Ok(&[' + ', '.join(cols) + '])' if pos == len(b) else err('ExtraBytes', pos)
        yield f'    desc({literal(b)}, {cap}, {want});'

    yield f'    oversized({LIMIT + 1}, {LIMIT});'


def front(tag, cap, name=b'', sql=b'', oids=(), kind=b'S', rows=0):
    if tag == b'P':
        if len(oids) > 65535:
            return 'TypeCount'
        body = (name + b'\0' + sql + b'\0' + pack('>H', len(oids))
                + b''.join(pack('>I', oid) for oid in oids))
    elif tag in (b'D', b'C'):
        if kind not in (b'S', b'P'):
            raise ValueError(kind)
        body = kind + name + b'\0'
    elif tag == b'E':
        if not 0 <= rows <= 2147483647:
            return 'InvalidRowLimit'
        body = name + b'\0' + pack('>i', rows)
    elif tag in (b'S', b'X'):
        body = b''
    else:
        raise ValueError(tag)
    size = len(body) + 4
    if size > min(cap, LIMIT):
        return 'MessageTooLarge'
    if b'\0' in name:
        return f'NameNul({name.index(0)})'
    if b'\0' in sql:
        return f'SqlNul({sql.index(0)})'
    return tag + pack('>i', size) + body


def frontend_catalog():
    def expect(x):
        if isinstance(x, str):
            return f'Err(FrontendError::{x})'
        return f'Ok({literal(x)})'

    for name, sql, ids, cap in [
        (b'', b'', [], 8), (b'', b'', [], 7),
        (b'', b'select $1', [], 17),
        (b'q', b'select $1', [23], 22),
        (b'q', b'select $1', [23], 21),
        (b'ab', b'x', [0, 16, 21, 23, 20, 25], 35),
        (b's', b'', [16909060, 2147483648, 4294967295], 21),
        (b'a\0b\0', b'\0', [], 13),
        (b'', b'xy\0z\0', [], 13),
        (b'\0', b'\0', [], 9),
        (b'\0', b'', [], 9),
    ]:
        want = expect(front(b'P', cap, name, sql, ids))
        yield f'    parsing({literal(name)}, {literal(sql)}, &{ids}, {cap}, {want});'

    for n, cap in [(65535, 262148), (65535, 262147), (65536, LIMIT), (65536, 0)]:
        result = front(b'P', cap, oids=[4294967295] * n)
        if isinstance(result, bytes):
            if result[9:] != b'\xff' * (4 * n):
                raise ValueError('OID run')
            result = result[:9]
        yield f'    many({n}, {cap}, {expect(result)});'

    for tag in (b'D', b'C'):
        for kind, name, cap in [
            (b'S', b'', 6), (b'P', b'', 6),
            (b'S', b'foo', 9), (b'P', b'ab', 8),
            (b'P', b'ab', 7), (b'S', b'a\0b\0', 10),
            (b'P', b'\0', 6),
        ]:
            k = 'Statement' if kind == b'S' else 'Portal'
            want = expect(front(tag, cap, name, kind=kind))
            yield f'    named({tag[0]}, ObjectKind::{k}, {literal(name)}, {cap}, {want});'

    for portal, rows, cap in [
        (b'', 0, 9), (b'', 0, 8), (b'p', 1, 10),
        (b'xy', 16909060, 11), (b'', 2147483647, 9),
        (b'', 2147483648, 9), (b'\0', 4294967295, 0),
        (b'xy\0z\0', 2, 14), (b'\0', 2, 9),
    ]:
        want = expect(front(b'E', cap, portal, rows=rows))
        yield f'    executing({literal(portal)}, {rows}, {cap}, {want});'

    for tag in (b'S', b'X'):
        for cap in (0, 3, 4, LIMIT + 1):
            yield f'    fixed({tag[0]}, {cap}, {expect(front(tag, cap))});'

    for tag, overhead in [(b'P', 8), (b'D', 6), (b'C', 6), (b'E', 9)]:
        for n in (LIMIT - overhead, LIMIT - overhead + 1):
            value = b'x' * n
            cap = LIMIT + 1
            result = (front(tag, cap, sql=value) if tag == b'P'
                      else front(tag, cap, value, kind=b'P', rows=2147483647))
            tail = b''
            if isinstance(result, bytes):
                start = result.index(value)
                tail = result[start + n:]
                result = result[:start]
            yield f'    large({tag[0]}, {n}, {cap}, {expect(result)}, {literal(tail)});'


def typed_catalog():
    import re

    def expected(raw, width):
        if re.fullmatch(rb'0|-?[1-9][0-9]*', raw) is None:
            return 'None'
        n = int(raw)
        edge = 1 << (width - 1)
        if not -edge <= n < edge:
            return 'None'
        val = f'i{width}::MIN' if n == -edge else str(n)
        return f'Some({val})'

    cases = [b'0', b'1', b'-1', b'10', b'-100', b'9007199254740993']
    for edge in (1 << 15, 1 << 31, 1 << 63):
        cases.extend(str(n).encode() for n in (-edge-1, -edge, edge-1, edge))
    cases += [b'', b'+', b'-', b'+1', b'00', b'01', b'-0', b'-01', b' 1',
              b'1 ', b'\t1', b'1\n', b'1.0', b'1e2', b'1_0', b'1\0', b'\xff',
              b'--1', b'18446744073709551616']
    for raw in cases:
        args = ', '.join(expected(raw, k) for k in (16, 32, 64))
        yield f'    integer({literal(raw)}, {args});'
    for raw in (b't', b'f', b'', b'T', b'F', b'true', b'false', b'1', b'0',
                b't ', b' f', b'f\0', b'\xff'):
        want = {b't': 'Some(true)', b'f': 'Some(false)'}.get(raw, 'None')
        yield f'    boolean({literal(raw)}, {want});'
    for count in (0, 65535, 65536):
        yield f'    count({count}, {str(count <= 65535).lower()});'


def consumer_catalog():
    def frame(tag, body=b''):
        return tag + pack('>i', 4 + len(body)) + body

    def field(name, oid, size):
        return name + b'\0' + pack('>IhIhih', 0, 0, oid, size, -1, 0)

    sql = b'SELECT $1 AS n, $2 AS b'
    values = (str(-(1 << 63)).encode(), b't')
    block = pack('>H', len(values)) + b''.join(pack('>i', len(v)) + v for v in values)
    request = (front(b'P', LIMIT, sql=sql, oids=(20, 16))
               + frame(b'B', bytes(4) + block + bytes(2))
               + front(b'D', LIMIT, kind=b'P') + front(b'E', LIMIT) + front(b'S', LIMIT))
    meta = pack('>H', 2) + field(b'n', 20, 8) + field(b'b', 16, 1)
    reply = (frame(b'1') + frame(b'2') + frame(b'T', meta) + frame(b'D', block)
             + frame(b'C', b'SELECT 1\0') + frame(b'Z', b'I'))
    yield f'    let expected: &[u8] = {literal(request)};'
    yield f'    let reply: &[u8] = {literal(reply)};'


def check(path, generate):
    lines = path.read_text(encoding="utf-8").splitlines()

    if lines.count(BEGIN) != 1 or lines.count(END) != 1:
        raise SystemExit("Expected exactly one marked vector catalog")

    start = lines.index(BEGIN)
    stop = lines.index(END)

    if stop <= start:
        raise SystemExit("Invalid vector catalog marker order")

    actual = lines[start + 1:stop]
    expected = list(generate())

    if actual != expected:
        diff = unified_diff(
            actual,
            expected,
            fromfile=str(path),
            tofile="independent Python expectations",
            lineterm="",
        )
        raise SystemExit("\n".join(diff))

    print(f"Checked {len(expected)} independent vectors in {path.name}")


def main():
    check(TESTS, catalog)
    check(TESTS.with_name("bind_tests.rt"), bind_catalog)
    check(TESTS.with_name("row_tests.rt"), row_catalog)
    check(TESTS.with_name("backend_tests.rt"), backend_catalog)
    check(TESTS.with_name("frontend_tests.rt"), frontend_catalog)
    check(TESTS.with_name("typed_tests.rt"), typed_catalog)
    check(ROOT / "consumer" / "src" / "lib.rt", consumer_catalog)


if __name__ == "__main__":
    main()
