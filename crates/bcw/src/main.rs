// SPDX-License-Identifier: GPL-2.0
//! bcw: see lib.rs and `bcw help`.

fn main() {
    let args: Vec<std::ffi::OsString> = std::env::args_os().skip(1).collect();
    let code = bcw::run(&args, &mut std::io::stdout().lock(), &mut std::io::stderr());
    bcw::engine::settle();
    std::process::exit(code);
}
