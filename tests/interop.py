#!/usr/bin/env python3
"""Offline, live PostgreSQL and Fang interoperability checks.

The Python code is trusted test infrastructure. It implements transport,
startup, fixture generation and independent expectations. It is outside
the Rattle proof boundary.

No mode downloads source or images. The live mode requires the exact
PostgreSQL image to have been pulled beforehand.

Python 3.10 or later, standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BINARY = "bazel-bin/cli/pg_cli"

POSTGRES = (
    "postgres@sha256:"
    "5bf055c7e002b432aea71501b03b09c53097f68e4456a87529efb48637fae579"
)

FANG_REV = "a3c42016c29f1209038ba497ede1f7ae188b9a75"
FANG_FILES = {
    "protocol.rs": (
        "da38b42d1644c38748b15ea387b04a2e6145452eae7c8e6cbb1e5028a89cbbd2"
    ),
    "client.rs": (
        "831da98817334d89a1766b557f30c03ee1554a8814be4163bb32d219e9b00a2a"
    ),
}

TOOLCHAIN = (
    "ghcr.io/martinshane/rattle-toolchain@sha256:"
    "31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137"
)

I16 = (-(1 << 15), (1 << 15) - 1)
I32 = (-(1 << 31), (1 << 31) - 1)
I64 = (-(1 << 63), (1 << 63) - 1)

WIDTHS = (
    (b"2", 21, I16),
    (b"4", 23, I32),
    (b"8", 20, I64),
)

TEXT = "π'\\\n雪".encode("utf-8")
OIDS = (21, 21, 23, 23, 20, 20, 16, 16, 25, 25, 25)

TYPED_VALUES = (
    str(I16[0]).encode("ascii"),
    str(I16[1]).encode("ascii"),
    str(I32[0]).encode("ascii"),
    str(I32[1]).encode("ascii"),
    str(I64[0]).encode("ascii"),
    str(I64[1]).encode("ascii"),
    b"t",
    b"f",
    TEXT,
    b"",
    None,
)

TYPED_SQL = (
    b"SELECT $1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11 FROM pgwire_fixture"
)
ZERO_SQL = b"SELECT FROM pgwire_fixture"
ERROR_SQL = b"SELECT * FROM pgwire_missing"
SHARED_SQL = b"select $1::text, $2::text"

MAX_REPLY = 65535
MAX_FRAMES = 64
SOCKET_SECONDS = 15
COMMAND_SECONDS = 60


def require(ok, description):
    if not ok:
        raise RuntimeError(description)


def equal(actual, expected, description):
    if actual != expected:
        if isinstance(actual, bytes) and isinstance(expected, bytes):
            at = next(
                (
                    i
                    for i, (a, b) in enumerate(zip(actual, expected))
                    if a != b
                ),
                min(len(actual), len(expected)),
            )
            raise RuntimeError(
                f"{description}: first difference at {at}, "
                f"lengths {len(actual)} and {len(expected)}"
            )
        raise RuntimeError(f"{description}: {actual!r} != {expected!r}")


def run(args, payload=b"", *, timeout=COMMAND_SECONDS, cwd=ROOT):
    return subprocess.run(
        args,
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=cwd,
        timeout=timeout,
        check=False,
    )


def checked(args, payload=b"", *, timeout=COMMAND_SECONDS, cwd=ROOT):
    result = run(args, payload, timeout=timeout, cwd=cwd)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace")[:2000]
        raise RuntimeError(
            f"{args[0]} failed with status {result.returncode}: {detail}"
        )
    return result.stdout


class Docker:
    """Use a local Docker daemon exclusively."""

    def __init__(self, path):
        path = Path(path).expanduser()
        require(path.is_absolute(), "Docker socket must be an absolute path")
        require(path.is_socket(), f"missing local Docker socket {path}")
        self.prefix = ["docker", "--host", "unix://" + str(path)]

    def command(self, *args):
        return self.prefix + list(args)

    def checked(self, *args, payload=b"", timeout=COMMAND_SECONDS):
        return checked(self.command(*args), payload, timeout=timeout)

    def run(self, *args, payload=b"", timeout=COMMAND_SECONDS):
        return run(self.command(*args), payload, timeout=timeout)


class CLI:
    """Invoke the linked executable locally or inside the project box."""

    def __init__(self, docker=None, box=None):
        if box is None:
            self.prefix = []
            self.binary = str(ROOT / BINARY)
        else:
            require(docker is not None, "a project box needs Docker")
            require(
                box and not box.startswith("-"),
                "invalid project box name",
            )
            self.prefix = docker.command(
                "exec", "-i", "-w", "/opt/site", box,
            )
            self.binary = BINARY

    def verdict(self):
        script = (
            'set -eu\n'
            'exe="$1"\n'
            'test -x "$exe"\n'
            'test -s "$exe.verdict"\n'
            'cmp "$exe" "$exe.verdict"\n'
            'test ! -e "$exe.verdict.axioms"\n'
            'test ! -L "$exe.verdict.axioms"\n'
            'sha256sum "$exe.verdict"\n'
        )

        digest = checked(
            self.prefix + ["bash", "-c", script, "verdict", self.binary]
        )

        print("CLI verdict", digest.decode("ascii").strip())

    def invoke(self, payload, expected_status=0):
        result = run(self.prefix + [self.binary], payload)
        equal(result.returncode, expected_status, "CLI exit status")
        equal(result.stderr, b"", "unexpected CLI stderr")
        require(len(result.stdout) <= 131072, "CLI output budget")
        if expected_status != 0:
            equal(result.stdout, b"", "refusal emitted output")
        return result.stdout

    def refuse(self, payload):
        self.invoke(payload, 2)


# Independent frontend byte construction.


def u16(n):
    return struct.pack("!H", n)


def u32(n):
    return struct.pack("!I", n)


def i32(n):
    return struct.pack("!i", n)


def packet(tag, body=b""):
    require(len(tag) == 1, "tag must have one byte")
    return tag + u32(4 + len(body)) + body


def string(raw):
    require(b"\0" not in raw, "NUL in fixture String")
    return raw + b"\0"


def query(sql):
    return packet(b"Q", string(sql))


def parse(sql, ids):
    return packet(
        b"P",
        string(b"") + string(sql) + u16(len(ids))
        + b"".join(u32(oid) for oid in ids),
    )


def value_block(values):
    parts = [u16(len(values))]
    for value in values:
        if value is None:
            parts.append(i32(-1))
        else:
            parts.extend((i32(len(value)), value))
    return b"".join(parts)


def bind(values):
    return packet(
        b"B",
        string(b"") + string(b"") + u16(0)
        + value_block(values) + u16(0),
    )


def extended(sql, ids, values):
    return b"".join(
        (
            parse(sql, ids),
            bind(values),
            packet(b"D", b"P\0"),
            packet(b"E", b"\0" + i32(0)),
            packet(b"S"),
        )
    )


def requests():
    return {
        b"Q": query(b"select 1"),
        b"Z": query(ZERO_SQL),
        b"T": extended(TYPED_SQL, OIDS, TYPED_VALUES),
        b"E": extended(ERROR_SQL, (), ()),
        b"F": extended(SHARED_SQL, (), (b"", None)) + packet(b"X"),
        b"X": packet(b"X"),
    }


# Independent synthetic backend fixtures and reports.


def description(oids, formats=None):
    if formats is None:
        formats = (0,) * len(oids)

    equal(len(oids), len(formats), "description arity")
    parts = [u16(len(oids))]

    sizes = {16: 1, 20: 8, 21: 2, 23: 4, 25: -1}

    for index, (oid, fmt) in enumerate(zip(oids, formats)):
        name = f"c{index}".encode("ascii")
        parts.append(string(name))
        parts.append(
            struct.pack(
                "!IhIhih",
                0,
                0,
                oid,
                sizes.get(oid, -1),
                -1,
                fmt,
            )
        )

    return packet(b"T", b"".join(parts))


def success(oids, values, *, ack=False, formats=None):
    return b"".join(
        (
            packet(b"1") + packet(b"2") if ack else b"",
            description(oids, formats),
            packet(b"D", value_block(values)),
            packet(b"C", string(b"SELECT 1")),
            packet(b"Z", b"I"),
        )
    )


def error_response(state):
    return (
        packet(
            b"E",
            b"SERROR\0VERROR\0C" + state
            + b"\0Msynthetic error\0\0",
        )
        + packet(b"Z", b"I")
    )


def hex_bytes(raw):
    return raw.hex().encode("ascii")


def report(oids, values, *, ack=False):
    equal(len(oids), len(values), "report arity")

    parts = [b"1\n2\n" if ack else b"", b"T\n"]

    for oid, value in zip(oids, values):
        encoded = b"-" if value is None else b"=" + hex_bytes(value)
        parts.append(str(oid).encode("ascii") + b" " + encoded + b"\n")

    parts.extend((b"C ", hex_bytes(b"SELECT 1"), b"\nZ I\n"))
    return b"".join(parts)


def error_report(state):
    return b"E " + hex_bytes(state) + b"\nZ I\n"


def preflight(cli):
    """Complete every local refusal before opening a database socket."""

    cli.verdict()

    supplied = {}

    for selector, expected in requests().items():
        actual = cli.invoke(selector)
        equal(actual, expected, f"frontend {selector!r}")
        supplied[selector] = actual

    for width, oid, bounds in WIDTHS:
        low, high = bounds

        for n in (low, -1, 0, 1, high):
            raw = str(n).encode("ascii")
            actual = cli.invoke(width + raw)
            equal(
                actual,
                extended(b"SELECT $1", (oid,), (raw,)),
                f"typed request {width!r} {n}",
            )

        for n in (low - 1, high + 1):
            cli.refuse(width + str(n).encode("ascii"))

        for bad in (b"", b"+1", b"-0", b"01", b" 1", b"1 ", b"\xff"):
            cli.refuse(width + bad)

    equal(cli.invoke(b"N"), b"EmbeddedNul(8)\n", "embedded NUL")
    equal(cli.invoke(b"B"), b"TooManyParams\n", "65536 parameters")

    print("Frontend bytes and pre-send scalar refusals agree")
    return supplied


def offline(cli):
    preflight(cli)

    for payload in (b"", b"?", b"Qx", b"T\n", b"r", b"w"):
        cli.refuse(payload)

    for raw in (
        b"",
        b"\x00\x09\x0a\x0f\x10\xab\xff",
        bytes(range(256)),
        bytes(range(256)) * 255 + bytes(range(255)),
    ):
        equal(cli.invoke(b"h" + raw), hex_bytes(raw), "hexadecimal spelling")

    # Selector plus 65535 bytes is exactly the input budget.
    largest = b"\xff" * 65535
    equal(
        cli.invoke(b"h" + largest),
        b"ff" * 65535,
        "exact input boundary",
    )
    cli.refuse(b"h" + b"x" * 65536)

    empty_z = packet(b"Z")
    equal(
        cli.invoke(b"w" + empty_z),
        b"MissingStatus(0)\n",
        "empty ReadyForQuery",
    )
    cli.refuse(b"w" + packet(b"Z", b"I"))
    cli.refuse(b"w" + empty_z + b"\0")

    controls = (
        ((23,), (b"1",), False),
        ((), (), False),
        (OIDS, TYPED_VALUES, True),
        ((25, 25), (b"", None), True),
    )

    for oids, values, ack in controls:
        raw = success(oids, values, ack=ack)

        equal(
            cli.invoke(b"r" + raw),
            report(oids, values, ack=ack),
            "synthetic response",
        )

        cli.refuse(b"r" + raw[:-1])
        cli.refuse(b"r" + raw + b"\0")
        cli.refuse(b"r" + raw[:-6] + empty_z)
        cli.refuse(b"r" + raw[:-6] + packet(b"Z", b"T"))

    state = b"42P01"
    error = error_response(state)

    equal(
        cli.invoke(b"r" + error),
        error_report(state),
        "synthetic SQLSTATE",
    )

    for bad in (
        error[:-1],
        error + b"\0",
        packet(b"E", b"SERROR\0Mbad\0\0") + packet(b"Z", b"I"),
        success((21,), (b"32768",)),
        success((23,), (b"-2147483649",)),
        success((20,), (b"9223372036854775808",)),
        success((16,), (b"true",)),
        success((25,), (b"\xff",)),
        success((700,), (b"1",)),
        success((23,), (b"1",), formats=(1,)),
        success((23,), ()),
        success((), (b"1",)),
        packet(b"1", b"x") + packet(b"2") + success((), ()),
        packet(b"2") + success((), ()),
        success((23,), (b"1",)).replace(
            b"SELECT 1\0",
            b"SELECT 2\0",
        ),
        b"T\0\0\0\x03",
    ):
        cli.refuse(b"r" + bad)

    print("Offline CLI controls agree")


# Live PostgreSQL path.


class DisposablePostgres:
    def __init__(self, docker):
        self.docker = docker
        suffix = secrets.token_hex(8)
        self.name = "pgwire-" + suffix
        self.network = "pgwire-net-" + suffix
        self.net_created = False
        self.started = False
        self.port = None

    def close(self):
        failures = []

        if self.started:
            result = self.docker.run("rm", "-f", self.name)
            if result.returncode != 0:
                # A --rm container can already have exited.
                probe = self.docker.run("inspect", self.name)
                if probe.returncode == 0:
                    failures.append("container " + self.name)
            self.started = False

        if self.net_created:
            result = self.docker.run("network", "rm", self.network)
            if result.returncode != 0:
                failures.append("network " + self.network)
            self.net_created = False

        require(not failures, "cleanup failed for " + ", ".join(failures))

    def start(self):
        self.docker.checked("image", "inspect", POSTGRES)

        self.docker.checked("network", "create", self.network)
        self.net_created = True

        # The random name belongs to this invocation. Mark it for cleanup
        # before starting, including the case of a timeout after creation.
        self.started = True

        self.docker.checked(
            "run",
            "--rm",
            "--detach",
            "--pull=never",
            "--name", self.name,
            "--network", self.network,
            "--publish", "127.0.0.1::5432",
            "--tmpfs", "/var/lib/postgresql:rw,size=512m",
            "--env", "POSTGRES_USER=pgwire",
            "--env", "POSTGRES_DB=pgwire",
            "--env", "POSTGRES_HOST_AUTH_METHOD=trust",
            "--env", "POSTGRES_INITDB_ARGS=--encoding=UTF8 --locale=C",
            POSTGRES,
        )

        binding = self.docker.checked(
            "port", self.name, "5432/tcp",
        ).decode("ascii").strip()

        host, separator, port = binding.rpartition(":")
        equal(host, "127.0.0.1", "PostgreSQL publication address")
        equal(separator, ":", "PostgreSQL port separator")
        require(port.isdecimal(), "invalid PostgreSQL publication port")

        self.port = int(port)
        require(1 <= self.port <= 65535, "PostgreSQL port range")

        deadline = time.monotonic() + 60

        while time.monotonic() < deadline:
            result = self.docker.run(
                "exec", self.name,
                "pg_isready", "-q",
                "-h", "127.0.0.1",
                "-p", "5432",
                "-U", "pgwire",
                "-d", "pgwire",
                timeout=5,
            )

            if result.returncode == 0:
                break

            time.sleep(0.25)
        else:
            raise RuntimeError("PostgreSQL readiness timeout")

        equal(
            self.psql("SHOW server_version_num;"),
            b"180007",
            "PostgreSQL server version",
        )

        self.psql("CREATE TABLE pgwire_fixture AS SELECT 1 AS n;")

    def psql(self, sql, *, allow_error=False):
        setting = "off" if allow_error else "on"

        raw = self.docker.checked(
            "exec", "-i", self.name,
            "psql",
            "-X", "-qAt",
            "-U", "pgwire",
            "-d", "pgwire",
            "-v", "ON_ERROR_STOP=" + setting,
            "-F", "|",
            "-P", "null=~",
            payload=(sql + "\n").encode("utf-8"),
        )

        return raw.removesuffix(b"\n")


def oracle(pg):
    """Obtain values through a separate PostgreSQL client connection."""

    equal(pg.psql("SELECT 1;"), b"1", "psql simple query")

    # The empty composite verifies both row count and absence of columns.
    zero = pg.psql(
        "SELECT count(*), min(row_to_json(z)::text) "
        "FROM (SELECT FROM pgwire_fixture) AS z;"
    )
    equal(zero, b"1|{}", "psql zero-column result")

    # Keep text transport unambiguous even for quotes and newlines.
    # The text value is assembled independently of the Rattle literal.
    typed = pg.psql(
        "SELECT "
        "'-32768'::int2, '32767'::int2, "
        "'-2147483648'::int4, '2147483647'::int4, "
        "'-9223372036854775808'::int8, "
        "'9223372036854775807'::int8, "
        "true, false, "
        "encode(convert_to("
        "chr(960)||chr(39)||chr(92)||chr(10)||chr(38634),"
        "'UTF8'),'hex'), "
        "encode(convert_to(''::text,'UTF8'),'hex'), "
        "encode(convert_to(NULL::text,'UTF8'),'hex') "
        "FROM pgwire_fixture;"
    )

    cells = typed.split(b"|")
    equal(len(cells), 11, "psql typed arity")

    values = list(cells[:8])

    for cell in cells[8:]:
        values.append(
            None if cell == b"~"
            else bytes.fromhex(cell.decode("ascii"))
        )

    equal(tuple(values), TYPED_VALUES, "psql fixture values")

    state = pg.psql(
        "SELECT * FROM pgwire_missing;\n"
        "\\echo :LAST_ERROR_SQLSTATE",
        allow_error=True,
    )

    equal(state, b"42P01", "psql missing-relation SQLSTATE")

    return {
        b"Q": (b"TDCZ", report((23,), (b"1",))),
        b"Z": (b"TDCZ", report((), ())),
        b"T": (b"12TDCZ", report(OIDS, values, ack=True)),
        b"E": (b"EZ", error_report(state)),
    }


def read_exact(sock, count, deadline):
    parts = bytearray()

    while len(parts) < count:
        remaining = deadline - time.monotonic()
        require(remaining > 0, "socket response deadline")
        sock.settimeout(remaining)

        part = sock.recv(count - len(parts))
        require(part, "unexpected PostgreSQL EOF")
        parts.extend(part)

    return bytes(parts)


def receive(sock, *, startup=False):
    """Read through one ReadyForQuery with independent transport limits."""

    deadline = time.monotonic() + SOCKET_SECONDS
    raw = bytearray()
    tags = bytearray()
    authenticated = False

    for _ in range(MAX_FRAMES):
        header = read_exact(sock, 5, deadline)
        tag = header[:1]
        size = struct.unpack("!I", header[1:])[0]

        require(4 <= size <= MAX_REPLY, "backend message length")
        require(
            len(raw) + 1 + size <= MAX_REPLY,
            "aggregate backend reply budget",
        )

        body = read_exact(sock, size - 4, deadline)
        raw.extend(header)
        raw.extend(body)
        tags.extend(tag)

        if startup:
            if tag == b"R":
                require(not authenticated, "duplicate authentication result")
                equal(body, u32(0), "trust authentication required")
                authenticated = True
            elif tag == b"S":
                require(authenticated, "ParameterStatus before AuthenticationOk")
            elif tag == b"K":
                require(authenticated, "BackendKeyData before AuthenticationOk")
                equal(len(body), 8, "protocol 3.0 BackendKeyData length")
            elif tag == b"Z":
                require(authenticated, "missing AuthenticationOk")
                equal(body, b"I", "startup transaction status")
                # Do not return or log startup metadata or cancellation keys.
                return b"", bytes(tags)
            else:
                raise RuntimeError("unexpected startup message")

        elif tag == b"Z":
            return bytes(raw), bytes(tags)

    raise RuntimeError("backend frame-count budget")


def startup(sock):
    body = (
        u32(196608)
        + b"user\0pgwire\0"
        + b"database\0pgwire\0"
        + b"client_encoding\0UTF8\0"
        + b"\0"
    )

    sock.settimeout(SOCKET_SECONDS)
    sock.sendall(u32(4 + len(body)) + body)
    receive(sock, startup=True)


def live(cli, docker):
    # No database socket exists until all frontends and refusals agree.
    supplied = preflight(cli)

    pg = DisposablePostgres(docker)

    def interrupted(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupted)

    try:
        pg.start()
        expected = oracle(pg)

        with socket.create_connection(
            ("127.0.0.1", pg.port),
            timeout=SOCKET_SECONDS,
        ) as sock:
            startup(sock)

            # One connection throughout, including error recovery.
            for selector in (b"Q", b"Z", b"T", b"E", b"Q"):
                sock.settimeout(SOCKET_SECONDS)
                sock.sendall(supplied[selector])

                raw, tags = receive(sock)
                want_tags, want_report = expected[selector]

                equal(tags, want_tags, f"backend tags {selector!r}")

                actual = cli.invoke(b"r" + raw)
                equal(actual, want_report, f"live report {selector!r}")

                print(
                    selector.decode("ascii"),
                    tags.decode("ascii"),
                    len(raw),
                    "response bytes, all packet split points accepted",
                )

            sock.settimeout(SOCKET_SECONDS)
            sock.sendall(supplied[b"X"])

        print("PostgreSQL 18.7 live interoperability checks agree")
    finally:
        try:
            pg.close()
        finally:
            signal.signal(signal.SIGTERM, previous)


# Host-rustc comparison. No Git operation, Cargo or network access.


def fang(cli, source):
    supplied = preflight(cli)
    source = source.resolve()

    files = {}

    for name, digest in FANG_FILES.items():
        raw = (source / "src" / name).read_bytes()
        equal(hashlib.sha256(raw).hexdigest(), digest, f"Fang {name} pin")
        files[name] = raw

    with tempfile.TemporaryDirectory(prefix="pgwire-fang-") as tmp:
        path = Path(tmp)
        (path / "protocol.rs").write_bytes(files["protocol.rs"])
        shutil.copyfile(ROOT / "tests" / "fang.rs", path / "main.rs")

        checked(
            [
                "rustc", "--edition=2021", "main.rs",
                "-o", str(path / "compare"),
            ],
            cwd=path,
        )

        def compare(selector):
            return checked(
                [str(path / "compare"), selector],
                cwd=path,
            )

        for selector in ("Q", "F", "X"):
            equal(
                compare(selector),
                supplied[selector.encode("ascii")],
                f"Fang shared encoder {selector}",
            )

        malformed = compare("N")

        equal(
            malformed,
            packet(b"Q", b"select 1\0select 2\0"),
            "Fang embedded NUL reproduction",
        )

        equal(
            cli.invoke(b"N"),
            b"EmbeddedNul(8)\n",
            "pg_wire NUL refusal",
        )

        wrapped = compare("B")

        expected = packet(
            b"B",
            b"\0\0" + u16(0) + u16(0)
            + i32(-1) * 65536 + u16(0),
        )

        equal(wrapped, expected, "Fang wrapped parameter count")
        equal(wrapped[9:11], b"\0\0", "Fang count word")
        equal(len(wrapped), 262157, "Fang standalone Bind length")

        equal(
            cli.invoke(b"B"),
            b"TooManyParams\n",
            "pg_wire parameter-count refusal",
        )

        empty = compare("Z")
        equal(empty, packet(b"Z"), "Fang complete empty Z envelope")

        equal(
            cli.invoke(b"w" + empty),
            b"MissingStatus(0)\n",
            "pg_wire empty ReadyForQuery refusal",
        )

        # Verify the location behind the separately documented static
        # observation. client.rs is never compiled or executed.
        client = files["client.rs"].splitlines()
        require(len(client) >= 670, "Fang client source extent")
        require(
            b"to > from" in client[669]
            and b"b'I'" in client[669],
            "Fang client empty-status fallback source location",
        )

    print("Fang revision", FANG_REV)
    print("Shared valid protocol functions compiled with host rustc agree")
    print("Embedded NUL and wrapped count reproduced offline")
    print("Fang protocol accepts the empty Z envelope")
    print("Idle fallback is a static finding in client.rs:670")
    print("pg_wire rejects all three malformed inputs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("mode", choices=("offline", "live", "fang"))
    parser.add_argument(
        "--box",
        help="existing local toolchain container with /opt/site built",
    )
    parser.add_argument(
        "--socket",
        default="/var/run/docker.sock",
        help="local Docker Unix socket",
    )
    parser.add_argument(
        "--fang",
        type=Path,
        default=None,
        help="local Fang source tree at the documented revision (fang mode)",
    )

    args = parser.parse_args()

    docker = None

    if args.box is not None or args.mode == "live":
        docker = Docker(args.socket)

    cli = CLI(docker, args.box)

    if args.mode == "offline":
        offline(cli)
    elif args.mode == "live":
        live(cli, docker)
    else:
        require(args.fang is not None, "fang mode needs --fang")
        fang(cli, args.fang)


if __name__ == "__main__":
    main()
