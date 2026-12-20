# Deliberate mutations

The proof checks rejected 191 single-site changes and seven coordinated changes.
In each coordinated case the implementation and its specification agreed on the
same mistake. A separate property caught it. The matching control builds passed
when that property was changed or removed. The 15 runtime checks below are
separate: they caught changes that compiled successfully.

These are development experiments on disposable copies at each stage, not tests
that CI reruns. The proof checks used `bazel build --config=recheck` on
`//pg_wire:pg_wire` or, for the CLI, `//cli:pg_cli` (`checked=off`, compiler
`f33002fb…`, upstream `3237c149`). A rejection counts only with a prover diagnostic
at the intended function or theorem, not a syntax or load error. The original
sources were restored, compared and rechecked after each suite.

Edits and expectations were proposed by Codex (gpt-6.3-astra) in read-only review rounds;
the worker (Claude) ran them and recorded the actual diagnostics below. This is internal
evidence, not an independent audit.

## Session 1: frame splitter, Query encoder, nullable value measurement (20 single + 1 coordinated)

| ID | Edit (paths under `pg_wire/`) | rc | First prover diagnostic |
|---|---|---|---|
| Q01 | `src/query.rt`: `find_byte(0, sql)` → `find_byte(1, sql)` | 1 | `pg_wire/src/query.rt:18:1` goal returns-in-Some, line 34 |
| Q02 | `src/query.rt`: `out.push(0);` → `out.push(1);` | 1 | `pg_wire/src/query.rt:18:1` goal returns, line 47 |
| Q03 | `src/query.rt`: `let n = sql.len() as u128 + 5;` → `let n = sql.len() as u128 + 4;` | 1 | `pg_wire/src/query.rt:18:1` goal returns-in-Some, line 34 |
| Q04 | `src/query.rt`: `if n > cap as u128 {` → `if n >= cap as u128 {` | 1 | `pg_wire/src/query.rt:18:1` goal returns-then-n-cap, line 26 |
| Q05 | `src/query.rt`: `out.push(b'Q');` → `out.push(b'P');` | 1 | `pg_wire/src/query.rt:18:1` goal returns, line 47 |
| Q06 | `src/query.rt`: `if n > MAX_MESSAGE as u128 {` → `if n > MAX_MESSAGE as u128 + 1 {` | 1 | `pg_wire/src/query.rt:18:1` goal returns-in-Some, line 34 |
| F01 | `src/frame.rt`: `let end = n + 1;` → `let end = n;` | 1 | `pg_wire/src/frame.rt:18:1` goal returns-then-have-end, line 46 |
| F02 | `src/frame.rt`: `if n < 4 {` → `if n < 3 {` | 1 | `pg_wire/src/frame.rt:18:1` goal returns, line 49 |
| F03 | `src/frame.rt`: `Scan::Whole(input[0], end)` → `Scan::Whole(input[0], have)` | 1 | `pg_wire/src/frame.rt:18:1` goal returns, line 49 |
| F04 | `src/frame.rt`: `if n > MAX_MESSAGE {` → `if n > MAX_MESSAGE + 1 {` | 1 | `pg_wire/src/frame.rt:18:1` goal returns-then-have-end, line 46 |
| F05 | `src/frame.rt`: `if n > cap {` → `if n >= cap {` | 1 | `pg_wire/src/frame.rt:18:1` goal returns-then-n-cap, line 36 |
| F06 | `src/frame.rt`: `Scan::Need(5 - have)` → `Scan::Need(6 - have)` | 1 | `pg_wire/src/frame.rt:18:1` goal returns-then-have-lt5, line 26 |
| F07 | `src/frame.rt`: `Scan::Need(end - have)` → `Scan::Need(end - have + 1)` | 1 | `pg_wire/src/frame.rt:18:1` goal returns-then-have-end, line 46 |
| F08 | `src/frame.rt`: `copy_chunk_at(input, 1)` → `copy_chunk_at(input, 0)` | 1 | `pg_wire/src/frame.rt:18:1` goal returns-then-n-lt4, line 32 |
| M01 | `src/values.rt`: `let mut total = 2u128;` → `let mut total = 1u128;` | 1 | `pg_wire/src/values.rt:40:1` goal loop-p-init, line 58 |
| M02 | `src/values.rt`: `total + 4 + payload(p) as u128` → `total + 3 + payload(p) as u128` | 1 | `pg_wire/src/values.rt:40:1` goal loop-p-preserved, line 58 |
| M03 | `src/values.rt`: `if params.len() > 65535 {` → `if params.len() >= 65535 {` | 1 | `pg_wire/src/values.rt:40:1` goal returns-then-len-ge65535, line 49 |
| M04 | `src/values.rt`: `None => return 0,` → `None => return 1,` | 1 | `pg_wire/src/values.rt:15:1` goal returns-in-None, line 21 |
| M05 | `src/values.rt`: `if cap < 2 {` → `if cap <= 2 {` | 1 | `pg_wire/src/values.rt:40:1` goal returns-then-cap-le2, line 53 |
| M06 | `src/values.rt`: `if total > cap as u128 {` → `if total >= cap as u128 {` | 1 | `pg_wire/src/values.rt:40:1` goal returns-then-total-cap, line 66 |
| G01 | `src/query.rt`: `out.push(b'Q');` → `out.push(b'P');`; `specs/Lib.antt`: `wire ≡ 81 ∷` → `wire ≡ 80 ∷` | 1 | `pg_wire/specs/Safety.antt:174:11` error: as printed, the two types differ only where one has `80` (expected), at the start, and the other has `81` (found) |

**G01 control.** G01's two edits plus removing `pub mod Safety` from `specs/Lib.antt`
and moving `specs/Safety.antt` out of the tree: build rc 0. The coordinated tag change is
therefore caught only by the independent frame grammar theorem.

## Session 2: Bind encoder (21 single + 1 coordinated + 1 control)

| ID | Edit (paths under `pg_wire/`) | rc | First prover diagnostic |
|---|---|---|---|
| V01 | `src/bind.rt`: `out.extend_from_bytes(b"\xff\xff\xff\xff");` → `out.extend_from_bytes(b"\x00\x00\x00\x00");` | 1 | `pg_wire/src/bind.rt:19:1` goal returns, line 36 |
| V02 | `src/bind.rt`: `let word = (bytes.len() as u32).to_be_bytes();` → `let word = 0u32.to_be_bytes();` | 1 | `pg_wire/src/bind.rt:19:1` goal returns, line 36 |
| V03 | `src/bind.rt`: `out.extend_from_bytes(bytes);` → `out.extend_from_bytes(b"");` | 1 | `pg_wire/src/bind.rt:19:1` goal returns, line 36 |
| V04 | `src/bind.rt`: `let count = (params.len() as u16).to_be_bytes();` → `let count = 0u16.to_be_bytes();` | 1 | `pg_wire/src/bind.rt:43:1` goal returns, line 60 |
| V05 | `src/bind.rt`: `write_one(p, out);` → `write_one(None, out);` | 1 | `pg_wire/src/bind.rt:43:1` goal loop-p-preserved, line 58 |
| V06 | `src/bind.rt`: `out.extend_from_bytes(&count);` → `out.extend_from_bytes(b"");` | 1 | `pg_wire/src/bind.rt:43:1` goal returns, line 60 |
| B01 | `src/bind.rt`: `if params.len() > 65535 {` → `if params.len() >= 65535 {` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-then-len-ge65535, line 132 |
| B02 | `src/bind.rt`: `if params.len() > 65535 {` → `if params.len() > 65536 {` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-else-measure_values, line 136 |
| B03 | `src/bind.rt`: `+ 10;` → `+ 9;` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-in-Some, line 155 |
| B04 | `src/bind.rt`: `if n > cap as u128 {` → `if n >= cap as u128 {` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-then-n-cap, line 147 |
| B05 | `src/bind.rt`: `if n > MAX_MESSAGE as u128 {` → `if n > MAX_MESSAGE as u128 + 1 {` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-in-Some, line 155 |
| B06 | `src/bind.rt`: `find_byte(0, portal)` → `find_byte(1, portal)` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-in-Some, line 155 |
| B07 | `src/bind.rt`: `find_byte(0, statement)` → `find_byte(1, statement)` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-in-Some-2, line 159 |
| B08 | `src/bind.rt`: `return Err(BindError::StatementNul(i));` → `return Err(BindError::PortalNul(i));` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-in-Some-2, line 159 |
| B09 | `src/bind.rt`: `out.push(b'B');` → `out.push(b'P');` | 1 | `pg_wire/src/bind.rt:68:1` goal returns, line 98 |
| B10 | `src/bind.rt`: `out.extend_from_bytes(portal);` → `out.extend_from_bytes(statement);` | 1 | `pg_wire/src/bind.rt:68:1` goal returns, line 98 |
| B11 | `src/bind.rt`: `out.extend_from_bytes(statement);` → `out.extend_from_bytes(portal);` | 1 | `pg_wire/src/bind.rt:68:1` goal returns, line 98 |
| B12 | `src/bind.rt`: `out.extend_from_bytes(b"\x00\x00"); // parameter formats` → `out.extend_from_bytes(b"\x00\x01"); // parameter formats` | 1 | `pg_wire/src/bind.rt:68:1` goal returns, line 98 |
| B13 | `src/bind.rt`: `out.extend_from_bytes(b"\x00\x00"); // result formats` → `out.extend_from_bytes(b"\x00\x01"); // result formats` | 1 | `pg_wire/src/bind.rt:68:1` goal returns, line 98 |
| B14 | `src/bind.rt`: `return Err(BindError::TooManyParams);` → `out.push(0); return Err(BindError::TooManyParams);` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-then-len-gt65535, line 132 |
| B15 | `src/bind.rt`: `return Err(BindError::PortalNul(i));` → `out.push(0); return Err(BindError::PortalNul(i));` | 1 | `pg_wire/src/bind.rt:119:1` goal returns-in-Some, line 155 |
| G02 | `src/bind.rt`: `out.extend_from_bytes(b"\xff\xff\xff\xff");` → `out.extend_from_bytes(b"\x00\x00\x00\x00");`; `specs/Bind.antt`: `field None = [ 255, 255, 255, 255 ]` → `field None = [ 0, 0, 0, 0 ]` | 1 | `pg_wire/specs/BindSafety.antt:180:6` error: computed as far as they go, the two types differ only where one has `255 ∷ 255 ∷ 255 ∷ 255 ∷ encoded ps` (expected) and the other has |
| G02C | `src/bind.rt`: `out.extend_from_bytes(b"\xff\xff\xff\xff");` → `out.extend_from_bytes(b"\x00\x00\x00\x00");`; `specs/Bind.antt`: `field None = [ 255, 255, 255, 255 ]` → `field None = [ 0, 0, 0, 0 ]`; `specs/BindSafety.antt`: `× (xs ≡ 255 ∷ 255 ∷ 255 ∷ 255 ∷ rest)` → `× (xs ≡ 0 ∷ 0 ∷ 0 ∷ 0 ∷ rest)` | 0 | control: build succeeds |

**G02** changes the NULL length word to zero in both the implementation and the executable
serialization spec, so every length and size statement stays true. It is rejected only by the
independent value-block grammar (`specs/BindSafety.antt:180`). **G02C** applies the same
change to that grammar as well; the build then succeeds (rc 0), which shows the independent
grammar is what caught G02. The control's edits never entered the restored tree.

Session 2 counts: 21 single-site defects, 1 coordinated defect rejected only by the
independent grammar, 1 control green.

## Session 3: DataRow decoder (18 single + 1 coordinated + 1 control)

| ID | Edit (paths under `pg_wire/`) | rc | First prover diagnostic |
|---|---|---|---|
| D01 | `src/row.rt`: `u16::from_be_bytes(copy_chunk_at(input, 0))` → `u16::from_le_bytes(copy_chunk_at(input, 0))` | 1 | `pg_wire/src/row.rt:17:1` goal returns, line 26 |
| D02 | `src/row.rt`: `u32::from_be_bytes(copy_chunk_at(input, 0))` → `u32::from_le_bytes(copy_chunk_at(input, 0))` | 1 | `pg_wire/src/row.rt:30:1` goal returns, line 39 |
| D03 | `src/row.rt`: `Some(bytes)` → `None` | 1 | `pg_wire/src/row.rt:45:1` goal returns, line 50 |
| D04 | `src/row.rt`: `if input.len() < 4 {` → `if input.len() <= 4 {` | 1 | `pg_wire/src/row.rt:61:1` goal returns-then-len-le4, line 75 |
| D05 | `src/row.rt`: `if n == 4294967295 {` → `if n == 4294967294 {` | 1 | `pg_wire/src/row.rt:61:1` goal returns-then-n-eq4294967294, line 82 |
| D06 | `src/row.rt`: `if n >= 2147483648 {` → `if n > 2147483648 {` | 1 | `pg_wire/src/row.rt:61:1` goal returns-then-width-len, line 92 |
| D07 | `src/row.rt`: `if width > tail.len() {` → `if width >= tail.len() {` | 1 | `pg_wire/src/row.rt:61:1` goal returns-then-width-len, line 92 |
| D08 | `src/row.rt`: `return Err(RowError::ShortValue(offset));` → `return Err(RowError::ShortValue(0));` | 1 | `pg_wire/src/row.rt:61:1` goal returns-then-width-len, line 92 |
| D09 | `src/row.rt`: `Ok((present(part), later))` → `Ok((None, later))` | 1 | `pg_wire/src/row.rt:61:1` goal returns, line 97 |
| D10 | `src/row.rt`: `Ok((present(part), later))` → `Ok((present(part), tail))` | 1 | `pg_wire/src/row.rt:61:1` goal returns, line 97 |
| D11 | `src/row.rt`: `out.push(item);` → `out.push(None);` | 1 | `pg_wire/src/row.rt:107:1` goal columns-preserved, line 141 |
| D12 | `src/row.rt`: `rest = later;` → `rest = input;` | 1 | `pg_wire/src/row.rt:107:1` goal columns-preserved, line 141 |
| D13 | `src/row.rt`: `return Err(RowError::Trailing(offset));` → `return Ok(out);` | 1 | `pg_wire/src/row.rt:107:1` goal returns-then-len-ne0, line 128 |
| D14 | `src/row.rt`: `if body.len() > MAX_MESSAGE {` → `if body.len() >= MAX_MESSAGE {` | 1 | `pg_wire/src/row.rt:168:1` goal returns-then-len-ge1048576, line 177 |
| D15 | `src/row.rt`: `if body.len() < 2 {` → `if body.len() <= 2 {` | 1 | `pg_wire/src/row.rt:168:1` goal returns-then-len-le2, line 181 |
| D16 | `src/row.rt`: `if count > max_columns {` → `if count >= max_columns {` | 1 | `pg_wire/src/row.rt:168:1` goal returns-then-count-max_columns, line 187 |
| D17 | `src/row.rt`: `let offset = total - rest.len();` → `let offset = rest.len();` | 1 | `pg_wire/src/row.rt:107:1` goal returns-then-len-ne0, line 128 |
| D18 | `src/row.rt`: `left -= 1;` → `left -= 0;` | 1 | `pg_wire/src/row.rt:107:1` goal columns-preserved, line 141 |
| G03 | `src/row.rt`: `if n == 4294967295 {` → `if n == 4294967294 {`; `specs/Row.antt`: `null_code = 4294967295` → `null_code = 4294967294` | 1 | `pg_wire/specs/RowSafety.antt:69:10` error: computed as far as they go, the two types differ only where one has `254` (expected) and the other has `255` (found) |
| G03C | `src/row.rt`: `if n == 4294967295 {` → `if n == 4294967294 {`; `specs/Row.antt`: `null_code = 4294967295` → `null_code = 4294967294`; `src/bind.rt`: `out.extend_from_bytes(b"\xff\xff\xff\xff");` → `out.extend_from_bytes(b"\xff\xff\xff\xfe");`; `specs/Bind.antt`: `field None = [ 255, 255, 255, 255 ]` → `field None = [ 255, 255, 255, 254 ]`; `specs/BindSafety.antt`: `xs ≡ 255 ∷ 255 ∷ 255 ∷ 255 ∷ rest` → `xs ≡ 255 ∷ 255 ∷ 255 ∷ 254 ∷ rest` | 0 | control: build succeeds |

**G03** changes the NULL length sentinel the decoder recognizes from -1 to -2 in both the
implementation and the executable decoder spec (`Row.antt` `null_code`), so the decoder and
its spec still agree. It is rejected only by the round-trip bridge to the session-2 serializer
(`specs/RowSafety.antt:69`, `marker : field None ≡ big_endian 4 null_code`). **G03C** applies the
same sentinel to the writer, writer spec and independent grammar as well; the build then succeeds
(rc 0), which shows the cross-codec theorem is what caught G03. D18 (`left -= 0`) was predicted at
`columns-smaller` and was actually rejected at `columns-preserved`.

Counts through session 3: 59 single-site defects rejected, 3 coordinated defects rejected only by an
independent theorem, 3 controls build green.

## Session 4a: backend control, diagnostics, RowDescription (42 single + 1 coordinated + 1 control)

| ID | Edit (paths under `pg_wire/`) | rc | First prover diagnostic |
|---|---|---|---|
| S01 | `src/cstring.rt`: `find_byte(0, bytes)?` → `find_byte(1, bytes)?` | 1 | `pg_wire/proofs/CString.antt:30:12` error: computed as far as they go, the two types differ only where one has `0` (expected) and the other has `1` (found) |
| S02 | `src/cstring.rt`: `(before, rest.split_at(1).1)` → `(before, rest.split_at(0).1)` | 1 | `pg_wire/src/cstring.rt:10:1` goal returns-clause-after, line 28 |
| S03 | `src/cstring.rt`: `(before, rest.split_at(1).1)` → `(rest, rest.split_at(1).1)` | 1 | `pg_wire/src/cstring.rt:10:1` goal returns-clause-before, line 28 |
| C01 | `src/control.rt`: `return Err(BackendError::MissingStatus(0));` → `return Ok(Transaction::Idle);` | 1 | `pg_wire/src/control.rt:15:1` goal returns-else-split_first, line 23 |
| C02 | `src/control.rt`: `if tail.len() != 0 {` → `if tail.len() > 1 {` | 1 | `pg_wire/src/control.rt:15:1` goal returns-then-status-eq73, line 31 |
| C03 | `src/control.rt`: `return Ok(Transaction::InTransaction);` → `return Ok(Transaction::Idle);` | 1 | `pg_wire/src/control.rt:15:1` goal returns-then-status-eq84, line 35 |
| C04 | `src/control.rt`: `return Ok(Transaction::Failed);` → `return Ok(Transaction::InTransaction);` | 1 | `pg_wire/src/control.rt:15:1` goal returns-then-status-eq69, line 39 |
| C05 | `src/control.rt`: `if tag == b'2' {` → `if tag == b'4' {` | 1 | `pg_wire/src/control.rt:46:1` goal returns-then-tag-eq52, line 56 |
| C06 | `src/control.rt`: `return Ok(Ack::PortalSuspended);` → `return Ok(Ack::NoData);` | 1 | `pg_wire/src/control.rt:46:1` goal returns-then-tag-eq115, line 72 |
| C07 | `src/control.rt`: `if body.len() != 0 {` → `if body.len() > 1 {` | 1 | `pg_wire/src/control.rt:83:1` goal returns, line 95 |
| C08 | `src/control.rt`: `return Err(BackendError::Unterminated(0));` → `return Ok(body);` | 1 | `pg_wire/src/control.rt:103:1` goal returns-else-cut, line 118 |
| C09 | `src/control.rt`: `if rest.len() != 0 {` → `if rest.len() > 1 {` | 1 | `pg_wire/src/control.rt:103:1` goal returns, line 125 |
| C10 | `src/control.rt`: `body.len() - rest.len()` → `body.len()` | 1 | `pg_wire/src/control.rt:103:1` goal returns-then-len-ne0, line 122 |
| C11 | `src/control.rt`: `if body.len() > MAX_MESSAGE {` → `if body.len() >= MAX_MESSAGE {` | 1 | `pg_wire/src/control.rt:103:1` goal returns-then-len-ge1048576, line 114 |
| E01 | `src/diagnostic.rt`: `return Err(BackendError::MissingTerminator(body.len()));` → `return Ok(out);` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-else-split_first, line 42 |
| E02 | `src/diagnostic.rt`: `if code == 0 {` → `if code == 1 {` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-then-len-ne0, line 49 |
| E03 | `src/diagnostic.rt`: `if bytes.len() != 0 {` → `if bytes.len() > 1 {` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-then-is_empty, line 53 |
| E04 | `src/diagnostic.rt`: `return Err(BackendError::EmptyFields(0));` → `return Ok(out);` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-then-is_empty, line 53 |
| E05 | `src/diagnostic.rt`: `if left == 0 {` → `if left <= 1 {` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-then-left-le1, line 60 |
| E06 | `src/diagnostic.rt`: `return Err(BackendError::Unterminated(offset + 1));` → `return Err(BackendError::Unterminated(offset));` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-else-cut, line 64 |
| E07 | `src/diagnostic.rt`: `out.push((code, text));` → `out.push((0, text));` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal scan-preserved, line 69 |
| E08 | `src/diagnostic.rt`: `rest = later;` → `rest = bytes;` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal scan-preserved, line 69 |
| E09 | `src/diagnostic.rt`: `left -= 1;` → `left -= 0;` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal scan-preserved, line 69 |
| E10 | `src/diagnostic.rt`: `if item.0 == code {` → `if item.0 != code {` | 1 | `pg_wire/src/diagnostic.rt:81:1` goal returns-then-item-code, line 91 |
| E11 | `src/diagnostic.rt`: `return Some(item.1);` → `return None;` | 1 | `pg_wire/src/diagnostic.rt:81:1` goal returns-then-item-code, line 91 |
| E12 | `src/diagnostic.rt`: `if body.len() > MAX_MESSAGE {` → `if body.len() >= MAX_MESSAGE {` | 1 | `pg_wire/src/diagnostic.rt:22:1` goal returns-then-len-ge1048576, line 31 |
| T01 | `src/description.rt`: `u32::from_be_bytes(copy_chunk_at(bytes, 0))` → `u32::from_le_bytes(copy_chunk_at(bytes, 0))` | 1 | `pg_wire/src/description.rt:18:1` goal returns, line 44 |
| T02 | `src/description.rt`: `i16::from_be_bytes(copy_chunk_at(bytes, 4))` → `i16::from_be_bytes(copy_chunk_at(bytes, 10))` | 1 | `pg_wire/src/description.rt:18:1` goal returns, line 44 |
| T03 | `src/description.rt`: `u32::from_be_bytes(copy_chunk_at(bytes, 6))` → `u32::from_be_bytes(copy_chunk_at(bytes, 0))` | 1 | `pg_wire/src/description.rt:18:1` goal returns, line 44 |
| T04 | `src/description.rt`: `i16::from_be_bytes(copy_chunk_at(bytes, 10))` → `i16::from_le_bytes(copy_chunk_at(bytes, 10))` | 1 | `pg_wire/src/description.rt:18:1` goal returns, line 44 |
| T05 | `src/description.rt`: `i32::from_be_bytes(copy_chunk_at(bytes, 12))` → `i32::from_le_bytes(copy_chunk_at(bytes, 12))` | 1 | `pg_wire/src/description.rt:18:1` goal returns, line 44 |
| T06 | `src/description.rt`: `u16::from_be_bytes(copy_chunk_at(bytes, 16))` → `u16::from_be_bytes(copy_chunk_at(bytes, 14))` | 1 | `pg_wire/src/description.rt:18:1` goal returns, line 44 |
| T07 | `src/description.rt`: `if meta.len() < 18 {` → `if meta.len() <= 18 {` | 1 | `pg_wire/src/description.rt:52:1` goal returns-then-len-le18, line 73 |
| T08 | `src/description.rt`: `if item.format > 1 {` → `if item.format > 2 {` | 1 | `pg_wire/src/description.rt:52:1` goal returns, line 82 |
| T09 | `src/description.rt`: `total - (meta.len() - 16)` → `total - (meta.len() - 15)` | 1 | `pg_wire/src/description.rt:52:1` goal returns-then-format-gt1, line 79 |
| T10 | `src/description.rt`: `Ok((item, meta.split_at(18).1))` → `Ok((item, meta.split_at(17).1))` | 1 | `pg_wire/src/description.rt:52:1` goal returns, line 82 |
| T11 | `src/description.rt`: `return Err(BackendError::ExtraBytes(total - rest.len()));` → `return Ok(out);` | 1 | `pg_wire/src/description.rt:88:1` goal returns-then-len-ne0, line 107 |
| T12 | `src/description.rt`: `rest = later;` → `rest = input;` | 1 | `pg_wire/src/description.rt:88:1` goal columns-preserved, line 120 |
| T13 | `src/description.rt`: `left -= 1;` → `left -= 0;` | 1 | `pg_wire/src/description.rt:88:1` goal columns-preserved, line 120 |
| T14 | `src/description.rt`: `if count > max_columns {` → `if count >= max_columns {` | 1 | `pg_wire/src/description.rt:139:1` goal returns-then-count-max_columns, line 158 |
| T15 | `src/description.rt`: `if body.len() < 2 {` → `if body.len() <= 2 {` | 1 | `pg_wire/src/description.rt:139:1` goal returns-then-len-le2, line 152 |
| T16 | `src/description.rt`: `if body.len() > MAX_MESSAGE {` → `if body.len() >= MAX_MESSAGE {` | 1 | `pg_wire/src/description.rt:139:1` goal returns-then-len-ge1048576, line 148 |
| G04 | `src/control.rt`: `if *status == b'T' {` → `if *status == b'F' {`; `specs/Control.antt`: `cond (eqb b 84) (Ok InTransaction)` → `cond (eqb b 70) (Ok InTransaction)` | 1 | `pg_wire/specs/Control.antt:58:32` error: as printed, the two types differ only where one has `Ok InTransaction` (expected), right after `ready (status_byte InTransaction ∷ []) ≡` |
| G04C | `src/control.rt`: `if *status == b'T' {` → `if *status == b'F' {`; `specs/Control.antt`: `cond (eqb b 84) (Ok InTransaction)` → `cond (eqb b 70) (Ok InTransaction)`; `specs/Control.antt`: `status_byte InTransaction = 84` → `status_byte InTransaction = 70` | 0 | control: build succeeds |

**G04** changes the ReadyForQuery spelling of "in transaction" from `T` (84) to `F` (70) in both the
implementation and the executable decoder spec, so the decoder and its spec still agree. It is
rejected only by the independent byte table in `specs/Control.antt` (`ready_complete`, line 58, and
`ready_sound`, line 68), which still says 84. **G04C** also changes that table to 70; the build then
succeeds (rc 0), which shows the independent table is what caught G04. E09 (`left -= 0`) was
predicted at `scan-smaller` and T13 at `columns-smaller`; both were actually rejected at the
`-preserved` invariant goal. S01 is rejected in the handwritten first-place bridge in
`proofs/CString.antt`, as predicted.

Counts through session 4a: 101 single-site defects rejected, 4 coordinated defects rejected only by an
independent theorem, 4 controls build green.

## Session 4b: frontend encoders Parse, Describe, Close, Execute, Sync, Terminate (39 single + 1 coordinated + 1 control)

| ID | Edit (paths under `pg_wire/`) | rc | First prover diagnostic |
|---|---|---|---|
| W01 | `src/frontend.rt`: `n <= cap as u128 && n <= MAX_MESSAGE as u128` → `n < cap as u128 && n <= MAX_MESSAGE as u128` | 1 | `pg_wire/src/frontend.rt:27:1` goal returns, line 32 |
| W02 | `src/frontend.rt`: `n <= cap as u128 && n <= MAX_MESSAGE as u128` → `n <= cap as u128 && n < MAX_MESSAGE as u128` | 1 | `pg_wire/src/frontend.rt:27:1` goal returns, line 32 |
| W03 | `src/frontend.rt`: `Some((prefix, _)) => Some(prefix.len()),` → `Some((prefix, _)) => Some(0),` | 1 | `pg_wire/src/frontend.rt:38:1` goal returns, line 46 |
| W04 | `src/frontend.rt`: `let bytes = n.to_be_bytes();` → `let bytes = n.to_le_bytes();` | 1 | `pg_wire/src/frontend.rt:56:1` goal returns, line 63 |
| W05 | `src/frontend.rt`: `out.push(tag);` → `out.push(0);` | 1 | `pg_wire/src/frontend.rt:67:1` goal returns, line 73 |
| W06 | `src/frontend.rt`: `write_word(n, out);` → `write_word(4, out);` | 1 | `pg_wire/src/frontend.rt:67:1` goal returns, line 73 |
| W07 | `src/frontend.rt`: `out.extend_from_bytes(value);` → `out.extend_from_bytes(b"");` | 1 | `pg_wire/src/frontend.rt:81:1` goal returns, line 87 |
| W08 | `src/frontend.rt`: `out.push(0);` → `out.push(1);` | 1 | `pg_wire/src/frontend.rt:81:1` goal returns, line 87 |
| P01 | `src/frontend.rt`: `(oids.len() as u16).to_be_bytes()` → `(oids.len() as u16).to_le_bytes()` | 1 | `pg_wire/src/frontend.rt:95:1` goal returns, line 112 |
| P02 | `src/frontend.rt`: `write_word(oid, out);` → `write_word(0, out);` | 1 | `pg_wire/src/frontend.rt:95:1` goal loop-oid-preserved, line 110 |
| P03 | `src/frontend.rt`: `if oids.len() > 65535 {` → `if oids.len() >= 65535 {` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns-then-len-ge65535, line 141 |
| P04 | `src/frontend.rt`: `return Err(FrontendError::TypeCount);` → `return Err(FrontendError::MessageTooLarge);` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns-then-len-gt65535, line 141 |
| P05 | `src/frontend.rt`: `let n = 8u128` → `let n = 7u128` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns-in-Some, line 154 |
| P06 | `src/frontend.rt`: `+ 4u128 * (oids.len() as u128);` → `+ 2u128 * (oids.len() as u128);` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns-in-Some, line 154 |
| P07 | `src/frontend.rt`: `if let Some(i) = first_nul(statement) {` → `if let Some(i) = first_nul(sql) {` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns-in-Some, line 154 |
| P08 | `src/frontend.rt`: `return Err(FrontendError::SqlNul(i));` → `return Err(FrontendError::SqlNul(0));` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns-in-Some-2, line 158 |
| P09 | `src/frontend.rt`: `write_header(b'P', n as u32, out);` → `write_header(b'Q', n as u32, out);` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns, line 166 |
| P10 | `src/frontend.rt`: `write_string(statement, out);` → `write_string(sql, out);` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns, line 166 |
| P11 | `src/frontend.rt`: `write_string(sql, out);` → `write_string(statement, out);` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns, line 166 |
| P12 | `src/frontend.rt`: `write_oids(oids, out);` → `write_oids(&[], out);` | 1 | `pg_wire/src/frontend.rt:128:1` goal returns, line 166 |
| K01 | `src/frontend.rt`: `ObjectKind::Statement => b'S',` → `ObjectKind::Statement => b'P',` | 1 | `pg_wire/src/frontend.rt:172:1` goal returns, line 180 |
| K02 | `src/frontend.rt`: `ObjectKind::Portal => b'P',` → `ObjectKind::Portal => b'S',` | 1 | `pg_wire/src/frontend.rt:172:1` goal returns, line 180 |
| K03 | `src/frontend.rt`: `let n = 6u128 + name.len() as u128;` → `let n = 5u128 + name.len() as u128;` | 1 | `pg_wire/src/frontend.rt:186:1` goal returns-in-Some, line 205 |
| K04 | `src/frontend.rt`: `if let Some(i) = first_nul(name) {` → `if let Some(i) = first_nul(b"") {` | 1 | `pg_wire/src/frontend.rt:186:1` goal returns, line 212 |
| K05 | `src/frontend.rt`: `out.push(kind_byte(kind));` → `out.push(b'S');` | 1 | `pg_wire/src/frontend.rt:186:1` goal returns, line 212 |
| K06 | `src/frontend.rt`: `write_string(name, out);` → `write_string(b"", out);` | 1 | `pg_wire/src/frontend.rt:186:1` goal returns, line 212 |
| K07 | `src/frontend.rt`: `write_object(b'D', kind, name, cap, out)` → `write_object(b'C', kind, name, cap, out)` | 1 | `pg_wire/src/frontend.rt:218:1` goal returns, line 229 |
| K08 | `src/frontend.rt`: `write_object(b'C', kind, name, cap, out)` → `write_object(b'D', kind, name, cap, out)` | 1 | `pg_wire/src/frontend.rt:235:1` goal returns, line 246 |
| X01 | `src/frontend.rt`: `if max_rows >= 2147483648 {` → `if max_rows > 2147483648 {` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns-then-not-room, line 279 |
| X02 | `src/frontend.rt`: `if max_rows >= 2147483648 {` → `if max_rows >= 2147483647 {` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns-then-max_rows-ge2147483647, line 273 |
| X03 | `src/frontend.rt`: `let n = 9u128 + portal.len() as u128;` → `let n = 8u128 + portal.len() as u128;` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns-in-Some, line 283 |
| X04 | `src/frontend.rt`: `if let Some(i) = first_nul(portal) {` → `if let Some(i) = first_nul(b"") {` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns, line 290 |
| X05 | `src/frontend.rt`: `write_header(b'E', n as u32, out);` → `write_header(b'D', n as u32, out);` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns, line 290 |
| X06 | `src/frontend.rt`: `write_string(portal, out);` → `write_string(b"", out);` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns, line 290 |
| X07 | `src/frontend.rt`: `write_word(max_rows, out);` → `write_word(0, out);` | 1 | `pg_wire/src/frontend.rt:261:1` goal returns, line 290 |
| Y01 | `src/frontend.rt`: `if !room(4, cap) {` → `if !room(5, cap) {` | 1 | `pg_wire/src/frontend.rt:296:1` goal returns-then-not-room, line 307 |
| Y02 | `src/frontend.rt`: `write_header(tag, 4, out);` → `write_header(tag, 5, out);` | 1 | `pg_wire/src/frontend.rt:296:1` goal returns, line 312 |
| Y03 | `src/frontend.rt`: `write_fixed(b'S', cap, out)` → `write_fixed(b'X', cap, out)` | 1 | `pg_wire/src/frontend.rt:317:1` goal returns, line 325 |
| Y04 | `src/frontend.rt`: `write_fixed(b'X', cap, out)` → `write_fixed(b'S', cap, out)` | 1 | `pg_wire/src/frontend.rt:330:1` goal returns, line 338 |
| G05 | `src/frontend.rt`: `ObjectKind::Statement => b'S',` → `ObjectKind::Statement => b'T',`; `specs/Frontend.antt`: `selector Statement = 83` → `selector Statement = 84` | 1 | `pg_wire/specs/FrontendSafety.antt:493:25` error: expected type `Select Statement (selector Statement)`, but this has type `selector Statement ≡ selector Statement` |
| G05C | `src/frontend.rt`: `ObjectKind::Statement => b'S',` → `ObjectKind::Statement => b'T',`; `specs/Frontend.antt`: `selector Statement = 83` → `selector Statement = 84`; `specs/FrontendSafety.antt`: `Select Statement b = b ≡ 83` → `Select Statement b = b ≡ 84` | 0 | control: build succeeds |

**G05** changes the Describe/Close statement selector from `S` (83) to `T` (84) in both the
implementation and the executable message spec, so they still agree. It is rejected only by the
independent selector grammar (`specs/FrontendSafety.antt:493`, `selector_ok Statement = refl`, whose
`Select` relation still requires 83). **G05C** also changes that grammar to 84; the build then
succeeds (rc 0), which shows the independent grammar is what caught G05.

Counts through session 4b: 140 single-site defects rejected, 5 coordinated defects rejected only by an
independent theorem, 5 controls build green.

## Session 5: scalar text (int2/int4/int8, bool) and typed parameter adapter (41 single + 1 coordinated + 1 control; 6 runtime controls)

| ID | Edit (paths under `pg_wire/`) | rc | First prover diagnostic |
|---|---|---|---|
| A01 | `src/scalar.rt`: `value.to_string()` → `0i64.to_string()` | 1 | `pg_wire/src/scalar.rt:32:1` goal returns, line 37 |
| A02 | `src/scalar.rt`: `return b"t";` → `return b"f";` | 1 | `pg_wire/src/scalar.rt:42:1` goal returns-then-value, line 48 |
| A03 | `src/scalar.rt`: `    b"f"` → `    b"t"` | 1 | `pg_wire/src/scalar.rt:42:1` goal returns, line 51 |
| A04 | `src/scalar.rt`: `if text == shown.as_str() {` → `if text != shown.as_str() {` | 1 | `pg_wire/src/scalar.rt:57:1` goal returns-then-not-eq, line 65 |
| A05 | `src/scalar.rt`: `return Some(value);` → `return Some(0);` | 1 | `pg_wire/src/scalar.rt:57:1` goal returns-then-eq, line 65 |
| A06 | `src/scalar.rt`: `Ok(value) => canonical(text, value),` → `Ok(value) => Some(value),` | 1 | `pg_wire/src/scalar.rt:74:1` goal returns, line 85 |
| A07 | `src/scalar.rt`, in `finish_parse`: `Err(_) => None,` → `Err(_) => Some(0),` | 1 | `pg_wire/src/scalar.rt:74:1` goal returns, line 85 |
| A08 | `src/scalar.rt`: `finish_parse(text, text.parse::<i64>())` → `finish_parse(text, "0".parse::<i64>())` | 1 | `pg_wire/proofs/Scalar.antt:26:9` error: computed as far as they go, the two types first differ where one has `it.args.text.now` (expected) and the other has `(48 ∷ [])` (fou |
| A09 | `src/scalar.rt`: `Ok(text) => read_text(text),` → `Ok(text) => Some(0),` | 1 | `pg_wire/src/scalar.rt:101:1` goal returns, line 111 |
| A10 | `src/scalar.rt`: `finish_utf8(from_utf8(raw))` → `finish_utf8(from_utf8(b"0"))` | 1 | `pg_wire/proofs/Scalar.antt:35:9` error: computed as far as they go, the two types differ only where one has `it.args.raw.now` (expected) and the other has `48 ∷ []` (found), |
| A11 | `src/scalar.rt`: `value < i16::MIN as i64` → `value <= i16::MIN as i64` | 1 | `pg_wire/src/scalar.rt:131:1` goal returns-then-value, line 139 |
| A12 | `src/scalar.rt`: `value > i16::MAX as i64` → `value >= i16::MAX as i64` | 1 | `pg_wire/src/scalar.rt:131:1` goal returns-then-value-2, line 143 |
| A13 | `src/scalar.rt`: `value < i32::MIN as i64` → `value <= i32::MIN as i64` | 1 | `pg_wire/src/scalar.rt:152:1` goal returns-then-value, line 160 |
| A14 | `src/scalar.rt`: `value > i32::MAX as i64` → `value >= i32::MAX as i64` | 1 | `pg_wire/src/scalar.rt:152:1` goal returns-then-value-2, line 164 |
| A15 | `src/scalar.rt`: `Some(value as i16)` → `Some(0i16)` | 1 | `pg_wire/src/scalar.rt:131:1` goal returns, line 146 |
| A16 | `src/scalar.rt`: `Some(value as i32)` → `Some(0i32)` | 1 | `pg_wire/src/scalar.rt:152:1` goal returns, line 167 |
| A17 | `src/scalar.rt`: `if rest.len() != 0 {` → `if rest.len() > 1 {` | 1 | `pg_wire/src/scalar.rt:172:1` goal returns-then-first-eq116, line 186 |
| A18 | `src/scalar.rt`: `if *first == b't' {` → `if *first == b'T' {` | 1 | `pg_wire/src/scalar.rt:172:1` goal returns-then-first-eq84, line 186 |
| A19 | `src/scalar.rt`: `if *first == b'f' {` → `if *first == b'F' {` | 1 | `pg_wire/src/scalar.rt:172:1` goal returns-then-first-eq70, line 190 |
| A20 | `src/scalar.rt`: `return Some(false);` → `return Some(true);` | 1 | `pg_wire/src/scalar.rt:172:1` goal returns-then-first-eq102, line 190 |
| U01 | `src/typed.rt`: `PgType::Smallint => 21,` → `PgType::Smallint => 23,` | 1 | `pg_wire/src/typed.rt:26:1` goal returns, line 37 |
| U02 | `src/typed.rt`: `PgType::Integer => 23,` → `PgType::Integer => 20,` | 1 | `pg_wire/src/typed.rt:26:1` goal returns, line 37 |
| U03 | `src/typed.rt`: `PgType::Bigint => 20,` → `PgType::Bigint => 21,` | 1 | `pg_wire/src/typed.rt:26:1` goal returns, line 37 |
| U04 | `src/typed.rt`: `PgType::Boolean => 16,` → `PgType::Boolean => 25,` | 1 | `pg_wire/src/typed.rt:26:1` goal returns, line 37 |
| U05 | `src/typed.rt`: `PgType::TextType => 25,` → `PgType::TextType => 16,` | 1 | `pg_wire/src/typed.rt:26:1` goal returns, line 37 |
| U06 | `src/typed.rt`: `Parameter::Null(t) => t,` → `Parameter::Null(t) => PgType::TextType,` | 1 | `pg_wire/src/typed.rt:42:1` goal returns, line 54 |
| U07 | `src/typed.rt`: `type_id(parameter_type(p))` → `type_id(PgType::Integer)` | 1 | `pg_wire/src/typed.rt:58:1` goal returns, line 63 |
| U08 | `src/typed.rt`: `Some(_) => false,` → `Some(_) => true,` | 1 | `pg_wire/src/typed.rt:69:1` goal returns, line 86 |
| U09 | `src/typed.rt`: `Parameter::Null(_) => true,` → `Parameter::Null(_) => false,` | 1 | `pg_wire/src/typed.rt:69:1` goal returns, line 86 |
| U10 | `src/typed.rt`: `Encoded::Digits(integer_text(n).into_bytes())` → `Encoded::Digits(integer_text(0).into_bytes())` | 1 | `pg_wire/src/typed.rt:92:1` goal returns, line 110 |
| U11 | `src/typed.rt`: `Encoded::Literal(bool_text(b))` → `Encoded::Literal(bool_text(!b))` | 1 | `pg_wire/src/typed.rt:92:1` goal returns, line 110 |
| U12 | `src/typed.rt`: `Parameter::Text(s) => Encoded::Literal(s.as_bytes()),` → `Parameter::Text(s) => Encoded::Absent,` | 1 | `pg_wire/src/typed.rt:92:1` goal returns, line 110 |
| U13 | `src/typed.rt`: `Parameter::Null(_) => Encoded::Absent,` → `Parameter::Null(_) => Encoded::Literal(b""),` | 1 | `pg_wire/src/typed.rt:92:1` goal returns, line 110 |
| U14 | `src/typed.rt`: `if items.len() > 65535 {` → `if items.len() >= 65535 {` | 1 | `pg_wire/src/typed.rt:126:1` goal returns-then-len-ge65535, line 134 |
| U15 | `src/typed.rt`: `if !allowed(p) {` → `if allowed(p) {` | 1 | `pg_wire/src/typed.rt:126:1` goal returns-then-allowed-1, line 142 |
| U16 | `src/typed.rt`: `ids.push(parameter_oid(p));` → `ids.push(25);` | 1 | `pg_wire/src/typed.rt:126:1` goal loop-p-preserved, line 140 |
| U17 | `src/typed.rt`: `storage.push(encode(p));` → `storage.push(Encoded::Absent);` | 1 | `pg_wire/src/typed.rt:126:1` goal loop-p-preserved, line 140 |
| U18 | `src/typed.rt`: `Encoded::Absent => None,` → `Encoded::Absent => Some(b""),` | 1 | `pg_wire/src/typed.rt:154:1` goal returns, line 165 |
| U19 | `src/typed.rt`: `Encoded::Literal(bytes) => Some(*bytes),` → `Encoded::Literal(bytes) => None,` | 1 | `pg_wire/src/typed.rt:154:1` goal returns, line 165 |
| U20 | `src/typed.rt`: `Encoded::Digits(bytes) => Some(bytes.as_slice()),` → `Encoded::Digits(bytes) => None,` | 1 | `pg_wire/src/typed.rt:154:1` goal returns, line 165 |
| U21 | `src/typed.rt`: `out.push(borrow_one(item));` → `out.push(None);` | 1 | `pg_wire/src/typed.rt:173:1` goal loop-item-preserved, line 182 |
| G06 | `src/typed.rt`: `Parameter::Int4(_) => PgType::Integer,` → `Parameter::Int4(_) => PgType::Smallint,`; `specs/Typed.antt`: `kind (Int4 _) = Integer` → `kind (Int4 _) = Smallint` | 1 | `pg_wire/specs/TypedSafety.antt:63:17` error: expected type `oid (Int4 field-0) ≡ (expected (Int4 field-0)).0`, but this has type `oid (Int4 field-0) ≡ oid (Int4 field-0)` |
| G06C | `src/typed.rt`: `Parameter::Int4(_) => PgType::Integer,` → `Parameter::Int4(_) => PgType::Smallint,`; `specs/Typed.antt`: `kind (Int4 _) = Integer` → `kind (Int4 _) = Smallint`; `specs/TypedSafety.antt`: `expected (Int4 x) = (23, borrowed (of_integer x))` → `expected (Int4 x) = (21, borrowed (of_integer x))` | 0 | control: build succeeds |

A08 and A10 are rejected in the handwritten `scalar-read_i64` returns proof in `proofs/Scalar.antt`
(lines 26 and 35), the location of that function's explicit answer, rather than in a generated
goal line.

**G06** changes the Int4 parameter's type from `Integer` (OID 23) to `Smallint` in both the
implementation (`src/typed.rt`) and the executable spec (`specs/Typed.antt`), so they still agree.
It is rejected only by the independent per-type expectation table
(`specs/TypedSafety.antt:63:17`, `expected (Int4 x) = (23, ...)`). **G06C** also changes that
table to 21; the build then succeeds (rc 0), which shows the independent table is what caught G06.

### Session 5 runtime controls (downstream `consumer` package; not counted as proof rejections)

These edits change what the example consumer asks for or accepts, not a proved contract, so the
proofs are expected to stay green. Each one was built with `--config=recheck` and the consumer's
plain test (`bazel test //consumer:consumer_test`) was run; rc 3 = Bazel test failure.

| ID | Edit | rc | Result |
|---|---|---|---|
| H01 | `consumer/src/lib.rt`: `Parameter::Int8(i64::MIN),` → `Parameter::Int8(i64::MAX),` | 3 | `consumer::extended_query` panicked; `//consumer:consumer_test` FAILED |
| H02 | `consumer/src/lib.rt`: `Parameter::Bool(true),` → `Parameter::Bool(false),` | 3 | `consumer::extended_query` panicked; `//consumer:consumer_test` FAILED |
| H03 | `consumer/src/lib.rt`: `ObjectKind::Portal,` → `ObjectKind::Statement,` | 3 | `consumer::extended_query` panicked; `//consumer:consumer_test` FAILED |
| H04 | `consumer/src/lib.rt`: `execute(b"", 0, DEFAULT_CAP, &mut out).ok()?;` → `execute(b"", 1, DEFAULT_CAP, &mut out).ok()?;` | 3 | `consumer::extended_query` panicked; `//consumer:consumer_test` FAILED |
| H05 | `consumer/src/lib.rt`: `if cols[0].type_oid != 20` → `if cols[0].type_oid != 23` | 3 | `consumer::extended_query` panicked; `//consumer:consumer_test` FAILED |
| H06 | `consumer/src/lib.rt`: `if rest.len() != 0 {` → `if rest.len() > 1 {` | 3 | `consumer::extended_query` panicked; `//consumer:consumer_test` FAILED |

Restored tree: library build rc 0 and consumer test rc 0; `diff -r` against the pristine copies is empty.

Counts through session 5: 181 single-site defects rejected, 6 coordinated defects rejected only by an
independent theorem, 6 controls build green. Runtime controls (6) are listed separately.

## Session 6: linked interoperability CLI `pg_cli` (10 single + 1 coordinated + 1 control; 9 runtime controls)

Proof mutations, built with `bazel build --config=recheck //cli:pg_cli` (paths from the repository root):

| ID | Edit | rc | First prover diagnostic |
|---|---|---|---|
| L01 | `cli/src/report.rt`: `return 48 + n;` → `return 49 + n;` | 1 | `cli/src/report.rt:27:1` goal returns-then-n-lt10, line 36 |
| L02 | `cli/src/report.rt`: `87 + n` → `86 + n` | 1 | `cli/src/report.rt:27:1` goal returns, line 39 |
| L03 | `cli/src/report.rt`: `out.push(digit(b / 16));` → `out.push(digit(b % 16));` | 1 | `cli/src/report.rt:43:1` goal returns, line 49 |
| L04 | `cli/src/report.rt`: `out.push(digit(b % 16));` → `out.push(digit(b / 16));` | 1 | `cli/src/report.rt:43:1` goal returns, line 49 |
| L05 | `cli/src/report.rt`: `octet(b, out);` → `octet(0, out);` | 1 | `cli/src/report.rt:54:1` goal loop-b-preserved, line 59 |
| L06 | `cli/src/report.rt`: `oid == 16 \|\| oid == 20 \|\| oid == 21 \|\| oid == 23 \|\| oid == 25` → `oid == 16 \|\| oid == 20 \|\| oid == 21 \|\| oid == 23 \|\| oid == 26` | 1 | `cli/src/report.rt:65:1` goal returns, line 70 |
| L07 | `cli/src/main.rt`: `n <= 65536` → `n < 65536` | 1 | `cli/src/main.rt:24:1` goal returns, line 29 |
| L08 | `cli/src/main.rt`: `n <= 131072` → `n <= 131073` | 1 | `cli/src/main.rt:34:1` goal returns, line 39 |
| L09 | `cli/src/main.rt`: `Vec::zeroed(65537)` → `Vec::zeroed(65536)` | 1 | `cli/src/main.rt:72:1` goal fill-init, line 78 |
| L10 | `cli/src/request.rt`: `out.extend_from_bytes(bytes);` → `out.extend_from_bytes(b"");` | 1 | `cli/src/request.rt:13:1` goal returns, line 20 |
| G07 | `cli/src/report.rt`: `87 + n` → `55 + n`; `cli/specs/Lib.antt`: `(87 + n)` → `(55 + n)` | 1 | `cli/specs/Lib.antt:43:22` (`digit_back`) error: check the values shown by hand |
| G07C | `cli/src/report.rt`: `87 + n` → `55 + n`; `cli/specs/Lib.antt`: `(87 + n)` → `(55 + n)`; `cli/specs/Lib.antt`: `leb 97 b && leb b 102` → `leb 65 b && leb b 70`; `cli/specs/Lib.antt`: `(b - 87)` → `(b - 55)` | 0 | control: build succeeds |

**G07** switches the report's hexadecimal letters from lowercase to uppercase in both the
implementation (`cli/src/report.rt`) and the executable spec (`cli/specs/Lib.antt` `digit`), so
they still agree and the expansion size is unchanged. It is rejected only by the independent
lowercase recognizer theorem `digit_back` (`cli/specs/Lib.antt:43`). **G07C** also changes that
recognizer to uppercase; the build then succeeds (rc 0), which shows `digit_back` is what caught
G07. G07C is also run against the independent Python oracle below, which rejects its output.

### Session 6 runtime controls (not counted as proof rejections)

These edits change decisions the CLI does not give full functional contracts (which request it
sends, how it renders or accepts a response). Each was built with `--config=recheck` (build rc
0, so the proofs stay green) and then checked by the independent host oracle
`python3 -IB tests/interop.py offline` (oracle rc 1 = rejected).

| ID | Edit | build rc | oracle rc | Oracle failure |
|---|---|---|---|---|
| J01 | `cli/src/request.rt`: `return query(b"select 1", DEFAULT_CAP).ok();` → `return query(b"select 2", DEFAULT_CAP).ok();` | 0 | 1 | `RuntimeError: frontend b'Q': first difference at 12, lengths 14 and 14` |
| J02 | `cli/src/request.rt`: `Parameter::Int8(i64::MIN),` → `Parameter::Int8(i64::MAX),` | 0 | 1 | `RuntimeError: frontend b'T': first difference at 118, lengths 273 and 274` |
| J03 | `cli/src/request.rt`: `Parameter::Null(PgType::TextType),` → `Parameter::Text(""),` | 0 | 1 | `RuntimeError: frontend b'T': first difference at 246, lengths 274 and 274` |
| J04 | `cli/src/report.rt`: `out.extend_from_bytes(b" -\n");` → `out.extend_from_bytes(b" =\n");` | 0 | 1 | `RuntimeError: synthetic response: first difference at 221, lengths 246 and 246` |
| J05 | `cli/src/report.rt`: `if cols[i].format != 0 \|\| !supported(oid) {` → `if cols[i].format > 1 \|\| !supported(oid) {` | 0 | 1 | `RuntimeError: CLI exit status: 0 != 2` |
| J06 | `cli/src/report.rt`: `let Ok(Transaction::Idle) = ready_for_query(status) else {` → `let Ok(Transaction::InTransaction) = ready_for_query(status) else {` | 0 | 1 | `RuntimeError: CLI exit status: 2 != 0` |
| J07 | `cli/src/report.rt`: `if missing != want {` → `if missing == want {` | 0 | 1 | `RuntimeError: CLI exit status: 2 != 0` |
| J08 | `cli/src/report.rt`: `let expected: &[u8] = b"SELECT 1";` → `let expected: &[u8] = b"SELECT 2";` | 0 | 1 | `RuntimeError: CLI exit status: 2 != 0` |
| G07C-oracle | same edits as G07C | 0 | 1 | `RuntimeError: hexadecimal spelling: first difference at 5, lengths 14 and 14` |

Restored tree: build rc 0, oracle rc 0, CLI verdict unchanged
(`afcd4e6311da66e95d68c2fa14f317fce5357773d3911d2744600d1b2c7a489f`); `diff -r` against the
pristine copies is empty.

Counts: 191 single-site defects rejected, 7 coordinated defects rejected only by an
independent theorem, 7 controls build green. Runtime controls (6 + 9) are listed separately.
