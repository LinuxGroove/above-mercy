//! Puts the version in: ABOVE_MERCY_VERSION, or the VERSION file CI writes
//! (tools/version.sh), or "dev".

fn main() {
    println!("cargo:rerun-if-env-changed=ABOVE_MERCY_VERSION");
    println!("cargo:rerun-if-changed=VERSION");
    let v = std::env::var("ABOVE_MERCY_VERSION").or_else(|_| std::fs::read_to_string("VERSION")).unwrap_or_else(|_| "dev".into());
    println!("cargo:rustc-env=ABOVE_MERCY_VERSION={}", v.trim());
}
