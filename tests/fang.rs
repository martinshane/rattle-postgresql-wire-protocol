//! Host-rustc comparison driver.
//!
//! tests/interop.py puts this file beside an independently supplied,
//! hash-checked copy of Fang's src/protocol.rs in a temporary directory.
//!
//! No Fang implementation is distributed with this driver.
//! No Coil runtime, authentication implementation or socket is used.

use std::env;
use std::io::{self, Write};

#[allow(dead_code)]
mod protocol;

fn main() {
    let selector = env::args().nth(1).expect("one comparison selector");
    let mut out = Vec::new();

    match selector.as_str() {
        "Q" => {
            protocol::query(&mut out, b"select 1");
        }

        "F" => {
            let values: [Option<&[u8]>; 2] = [Some(b""), None];

            protocol::parse(
                &mut out,
                b"",
                b"select $1::text, $2::text",
            );
            protocol::bind(&mut out, b"", &values);
            protocol::describe_portal(&mut out);
            protocol::execute(&mut out);
            protocol::sync(&mut out);
            protocol::terminate(&mut out);
        }

        "X" => {
            protocol::terminate(&mut out);
        }

        "N" => {
            protocol::query(&mut out, b"select 1\0select 2");
        }

        "B" => {
            let values: Vec<Option<&[u8]>> = vec![None; 65536];
            protocol::bind(&mut out, b"", &values);
        }

        "Z" => {
            let packet = b"Z\0\0\0\x04";

            assert!(matches!(
                protocol::frame(packet, 1048576),
                protocol::Frame::Message(b'Z', 5)
            ));

            out.extend_from_slice(packet);
        }

        _ => panic!("unknown comparison selector"),
    }

    io::stdout().write_all(&out).expect("comparison output");
}
