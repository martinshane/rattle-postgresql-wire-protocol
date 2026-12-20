# PostgreSQL wire protocol (pgwire) for Rattle

`pg_wire` is a PostgreSQL wire protocol library for [Anthropic's Rattle programming language](https://github.com/anthropics/rattle).
It encodes simple and extended queries and parses Postgres responses, including
row descriptions, nullable values and server errors. Rattle checks the code
against formal specifications for the supported protocol 3.0 messages.

Use it for the message layer of a Postgres client. Your application handles
sockets, startup, authentication and TLS. This isn't a complete database driver.

[Run the checks](#run-the-checks) · [Build a typed query](#build-a-typed-query) · [Proofs and limits](TRUST.md) · [GitHub Actions](https://github.com/martinshane/rattle-postgresql-wire-protocol/actions/workflows/check.yml)

## What does `select 1` look like on the wire?

`pg_wire::query(b"select 1", pg_wire::DEFAULT_CAP)` produces a 14-byte
[Query message](https://www.postgresql.org/docs/18/protocol-message-formats.html):

```text
51   00 00 00 0d   73 65 6c 65 63 74 20 31   00
 Q    length: 13          select 1           NUL
```

The length counts the four bytes of the length field itself, but not the
`Q` tag. A parser that consumes only 13 bytes leaves the final NUL in the
buffer. [The frame parser](pg_wire/src/frame.rt) returns `Whole(81, 14)`
for this packet, so the next message starts at offset 14.

## PostgreSQL protocol 3.0 API

| Area | Public API |
| --- | --- |
| Framing | `frame`, `Scan` |
| Simple query | `query` |
| Extended query | `parse`, `bind`, `describe`, `execute`, `close`, `sync` |
| Connection exit | `terminate` |
| Typed parameters | `Parameter`, `PgType`, `parameters`, `views` |
| Nullable value block size | `measure_values` |
| Results | `row_description`, `data_row`, `command_complete` |
| Diagnostics | `diagnostic_fields`, `diagnostic_field` |
| Control | `acknowledgement`, `ready_for_query` |
| Scalar input and output | `integer_text`, `bool_text`, `read_i16`, `read_i32`, `read_i64`, `read_bool` |

See the [Rattle API](pg_wire/src/lib.rt), [specifications and theorems](pg_wire/specs)
and [implementation proofs](pg_wire/proofs).

## Run the checks

For a quick check with Git and Python 3.10 or later:

```bash
git clone https://github.com/martinshane/rattle-postgresql-wire-protocol.git
cd rattle-postgresql-wire-protocol
python3 -IB tests/vectors.py
```

Python regenerates 257 expected test vectors and compares them with the
Rattle fixtures. This step doesn't compile Rattle or test the library itself.

For the full check, use Bash and a local Docker daemon with amd64 support.
Allow four CPUs and 16 GiB of RAM for the build container, plus room for
the host and the test database. **The first build needs network access.**
Bazel fetches dependencies from the Bazel Central Registry and GitHub.
Run these commands from the repository root in the same shell:

```bash
IMAGE=ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137
docker pull --platform linux/amd64 "$IMAGE"
docker run --name pgwire-box --init -d --platform linux/amd64 \
  --cpus=4 --memory=16g -w /opt/site "$IMAGE" sleep 43200
git archive HEAD | docker exec -i pgwire-box tar -xf -
docker exec pgwire-box bash scripts/check.sh project
docker exec pgwire-box bash scripts/check.sh downstream
```

Look for `pg_wire project checks passed` and `pg_wire external module checks passed`.
The [check script](scripts/check.sh) checks the compiler digest, verifies
the linked programs against their verdict files, rejects axiom sidecars
and runs the library and consumer tests. It also compares the CLI with
Python's expected output without connecting to a database.

To see the query bytes above, run:

```bash
printf Q | docker exec -i pgwire-box bazel-bin/cli/pg_cli | od -An -tx1
```

Keep `pgwire-box` for the [live PostgreSQL test](#test-against-postgresql-187)
or remove it with `docker rm -f pgwire-box`. The [CI workflow](.github/workflows/check.yml)
runs the project, live database and downstream checks on pushes to `main`,
pull requests and manual runs.

## Supported build

The current target is `x86_64-linux`.

| Component | Pin |
| --- | --- |
| Rattle | `3237c1496bb7566637d2bacf51c67d8c984d4e56` |
| Bazel | `9.3.1` |
| Compiler SHA-256 | `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0` |
| Toolchain image | `ghcr.io/martinshane/rattle-toolchain@sha256:31c9d8ccd5b2340cdeeaab08a767a8aa426a063632bd0c123c2c7d358234e137` |

Apple Silicon hosts can use an amd64 Linux container with compatible
x86-64 emulation. The native PostgreSQL fixture can run separately.

The [Rattle toolchain image](https://github.com/martinshane/rattle-toolchain)
includes the compiler. Bazel still has to check the upstream proofs.

## Use it in another module

Start with [the complete downstream module](tests/downstream), including
its `.bazelrc`, `.bazelversion`, [entry point](tests/downstream/src/main.rt)
and [proof](tests/downstream/proofs/Lib.antt). The following layout matches
the downstream check.

    /opt/rattle/rattle/    pinned Rattle workspace
    /opt/site/             pg_wire checkout
    /opt/probe/            your module

In the consuming module's `MODULE.bazel`:

    module(name = "my_application")

    bazel_dep(name = "rattle")
    bazel_dep(name = "rattle_pgwire")

    local_path_override(
        module_name = "rattle",
        path = "../rattle/rattle",
    )

    local_path_override(
        module_name = "rattle_pgwire",
        path = "../site",
    )

In your application's `BUILD.bazel`:

    load("@rattle//bazel:rules.bzl", "rattle_binary")

    rattle_binary(
        name = "application",
        deps = [
            "@rattle//library/std",
            "@rattle_pgwire//pg_wire:pg_wire",
        ],
    )

Use the same Rattle revision and target as the library.

## Build a typed query

This function excerpt builds a parameterized query using Parse, Bind,
Describe, Execute and Sync. Keep the returned storage alive while borrowing
its Bind views. See [the consumer example](consumer/src/lib.rt) for the
matching response decoder and test.

    #![targets("x86_64-linux")]

    use pg_wire::{DEFAULT_CAP, ObjectKind, Parameter};
    use pg_wire::{parameters, views};
    use pg_wire::{parse, bind, describe, execute, sync};

    #[total]
    fn request() -> Option<Vec<u8>> {
        let input = [
            Parameter::Int8(i64::MIN),
            Parameter::Bool(true),
        ];

        let (ids, storage) = parameters(&input)?;
        let values = views(storage.as_slice());
        let mut out = Vec::new();

        parse(
            b"",
            b"SELECT $1 AS n, $2 AS b",
            ids.as_slice(),
            DEFAULT_CAP,
            &mut out,
        ).ok()?;

        bind(
            b"",
            b"",
            values.as_slice(),
            DEFAULT_CAP,
            &mut out,
        ).ok()?;

        describe(
            ObjectKind::Portal,
            b"",
            DEFAULT_CAP,
            &mut out,
        ).ok()?;

        execute(b"", 0, DEFAULT_CAP, &mut out).ok()?;
        sync(DEFAULT_CAP, &mut out).ok()?;

        Some(out)
    }

The separate downstream module imports a public theorem. Its `replay`
function proves the text round trip for every signed 64-bit integer.
The executable tests the minimum and maximum values.

## Parse a Postgres response stream

Pass the accumulated bytes to `frame` with an application-selected cap.

- `Need(n)` requests additional header or message bytes.
- `Bad` rejects the current header.
- `Whole(tag, end)` identifies one complete message.

For `Whole`, the body begins at offset 5 and ends immediately before
`end`. Preserve the suffix beginning at `end` for the next call.

Dispatch the body according to its tag. A successful frame check
alone does not validate a message's body.

`data_row` returns nullable borrowed slices. `None` denotes SQL NULL.
A present slice of length zero denotes an empty value.

`measure_values` covers just the count and the nullable values. The declared
Bind length adds 10 bytes plus the lengths of the portal and statement names.
The tag takes one more byte on the wire.

Validate the result column's type OID and format before selecting a
scalar reader. A scalar reader's `None` denotes a refused present value.

## Limits

- Protocol 3.0 tagged messages.
- Maximum declared message length of 1,048,576 bytes.
- The four-byte length is included in that limit. The tag is additional.
- Caller-selected smaller message caps.
- At most 65,535 parameters or Parse type OIDs.
- Separate caller budgets for decoded columns and diagnostic fields.
- Zero format-code counts in Bind, using text format throughout.
- Nonnegative Execute row counts through 2,147,483,647.
- Canonical signed decimal int2, int4 and int8 values.
- Canonical PostgreSQL boolean output bytes `t` and `f`.
- UTF-8 typed Text parameters without embedded NUL.
- First occurrence wins for diagnostic lookup. The field list retains
  duplicates and unknown codes in wire order.

The raw nullable Bind interface accepts byte strings. Applications
that need typed UTF-8 text should use the typed parameter adapter.

The application must supply aggregate buffering, result-count and
row-count limits. It also owns deadlines and connection recovery.

Startup, authentication, TLS, sockets, cancellation, COPY, asynchronous
notifications and a general pipelining state machine are outside this
library's supported scope.

## What formal verification checks

Postgres encodes a NULL field as `ff ff ff ff` and an empty field as
`00 00 00 00`. In [experiment G02](MUTATIONS.md), we changed both the
Bind encoder and its specification to write NULL as empty. They agreed
with each other, but [a separate check on the byte layout](pg_wire/specs/BindSafety.antt)
still rejected the change. When we changed that check too, the build passed.

The library's contracts cover exact encoding, local refusal conditions,
bounded message framing, strict body consumption, nullable-value
correspondence and canonical scalar conversion.

Independent grammar theorems provide additional checks on the
executable specifications. Examples include `Safety.frame_safe`,
`BindSafety.values_safe`, `RowSafety.round_trip` for successfully measured
nullable blocks (including the difference between NULL and empty),
`ScalarSafety.int8_round_trip` and `TypedSafety.aligned`.

The contracts concern bytes and mathematical values. They make no
claim about SQL validity, server-side type coercion, authorization,
transaction semantics or the authenticity of a peer.

See [TRUST.md](TRUST.md) for the proof boundary and
[MUTATIONS.md](MUTATIONS.md) for deliberate defect experiments.

## Test against PostgreSQL 18.7

The live harness uses a disposable PostgreSQL 18.7 container.

    PG=postgres@sha256:5bf055c7e002b432aea71501b03b09c53097f68e4456a87529efb48637fae579

    docker pull "$PG"

    python3 -IB tests/interop.py live --box pgwire-box

If Docker Desktop exposes its socket under the user's home directory,
add `--socket "$HOME/.docker/run/docker.sock"`.

The harness uses a fresh database, one synthetic table and a random
loopback port. It creates a dedicated Docker bridge, uses temporary
database storage and removes the container and network on completion.

The host performs protocol 3.0 startup and requires trust
authentication. It accepts no password challenge. Neither production
credentials nor a production database address are inputs.

The checks cover signed extrema, six one-step overflow refusals before
connection, booleans, UTF-8, punctuation, newlines, empty and NULL
text, a zero-column row, an extended-query error followed by Sync and
a subsequent successful query on the same connection.

The CLI checks each captured post-startup response packet at every shorter
prefix and at its full length. Python handles TCP reads, startup and response
assembly. The host compares decoded results with a separate `psql -X`
session, including SQLSTATE `42P01` for a missing table.

This is an interoperability test of a specific fixture. The Python
transport and the server are outside the proof boundary.

## Fang comparison

The optional comparison uses an existing local copy of
`chalfel/fang` at commit
`a3c42016c29f1209038ba497ede1f7ae188b9a75`.

Supply a checkout or extract the two source files from an existing
local Git mirror.

    mkdir -p /tmp/pgwire-fang
    git -C /path/to/fang archive \
      a3c42016c29f1209038ba497ede1f7ae188b9a75 \
      src/protocol.rs src/client.rs \
      | tar -xf - -C /tmp/pgwire-fang

    python3 -IB tests/interop.py fang \
      --box pgwire-box \
      --fang /tmp/pgwire-fang

The script checks both source digests. It compiles only Fang's
IO-free protocol functions with host `rustc`. The temporary comparison
directory is removed automatically.

The shared valid Query and extended-query cases are compared
byte-for-byte. Separate controls examine embedded NUL, the first
unrepresentable parameter count and an empty ReadyForQuery body.

The empty-body fallback in Fang's client is a source observation.
The comparison executable checks its protocol framing function only.

Fang source is not bundled. The comparison makes no security claim
and exercises neither Coil nor Fang's networking runtime.

## Cleanup

    docker rm -f pgwire-box

The live PostgreSQL container has its own automatic cleanup.

## License and related projects

[Zero-Clause BSD (0BSD)](LICENSE). You can use, change and redistribute
this source, including in commercial software, without an attribution
requirement. [NOTICE](NOTICE) records the source history and external dependencies.

This is an independent project by [Shane Martin](https://github.com/martinshane),
built with Claude and Codex. For more Rattle examples, see
[Rattle Web](https://github.com/martinshane/rattle-web) and
[Rattle ML](https://github.com/martinshane/rattle-ml).
