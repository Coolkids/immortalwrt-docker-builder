#!/usr/bin/env python3
"""Stage only the signed glibc APK feeds from a completed firmware build."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

# GitHub Pages limits deployed sites to 1 GB.
MAX_SITE_BYTES = 1_000_000_000
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*")
# OpenWrt uses ~ in git-snapshot versions (date~commit).
SAFE_APK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+~-]*\.apk")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def regular(path):
    return path.is_file() and not path.is_symlink()


def prepare(source, output, public_key, site_url, source_commit, run_url):
    config = (source / ".config").read_text()
    for line in (
        'CONFIG_LIBC="glibc"',
        "CONFIG_LIBC_USE_GLIBC=y",
        "CONFIG_USE_APK=y",
        "CONFIG_SIGNED_PACKAGES=y",
        "CONFIG_PER_FEED_REPO=y",
        "CONFIG_TARGET_x86_64=y",
    ):
        require(line in config.splitlines(), f"Publication refused: missing {line}")

    require(regular(public_key), "Missing APK public key")
    pem = public_key.read_bytes()
    require(b"-----BEGIN PUBLIC KEY-----" in pem and b"PRIVATE KEY" not in pem,
            "Expected only an APK public key")
    apk = source / "staging_dir/host/bin/apk"
    require(apk.is_file(), "Build's host APK tool is missing")
    packages = source / "bin/packages/x86_64"
    require(packages.is_dir() and not packages.is_symlink(), "Missing x86_64 APK feeds")
    require(not output.exists() or (output.is_dir() and not output.is_symlink()
                                    and not any(output.iterdir())),
            "Pages output must be empty (no merging with old packages)")
    require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", source_commit), "Invalid source commit")

    feeds = []
    total = 0
    with tempfile.TemporaryDirectory(prefix="apk-pages-keys-") as tmp:
        key_dir = Path(tmp)
        (key_dir / "public-key.pem").write_bytes(pem)
        for feed in sorted(packages.iterdir()):
            if not feed.is_dir():
                continue
            require(not feed.is_symlink() and SAFE_NAME.fullmatch(feed.name),
                    f"Invalid feed directory: {feed.name}")
            files = sorted(feed.glob("*.apk"))
            if not files:
                continue
            index = feed / "packages.adb"
            require(regular(index) and index.stat().st_size > 0,
                    f"Missing signed packages.adb in {feed.name}")
            for path in files:
                require(regular(path) and path.stat().st_size > 0 and SAFE_APK_NAME.fullmatch(path.name),
                        f"Invalid APK: {path}")
            # Use only our configured public key, not the system keyring, and
            # never --allow-untrusted. Verify the signed index and every APK.
            for batch in [[index]] + [files[i:i+100] for i in range(0, len(files), 100)]:
                subprocess.run([str(apk), "--keys-dir", str(key_dir), "--quiet",
                                "verify", *map(str, batch)], check=True)
            publish = [index, *files]
            for name in ("index.json", "Packages.manifest"):
                optional = feed / name
                if regular(optional):
                    publish.append(optional)
            total += sum(p.stat().st_size for p in publish)
            require(total < MAX_SITE_BYTES, "APK feeds exceed GitHub Pages' 1 GB site limit")
            feeds.append((feed.name, publish, len(files)))

    require(feeds, "No signed APK feeds found; refusing to publish an empty site")
    require(any(name != "base" for name, _, _ in feeds), "No non-base APK feeds found")
    output.mkdir(parents=True, exist_ok=True)
    repositories = []
    rows = []
    summary = []
    site_url = site_url.rstrip("/")
    for name, files, count in feeds:
        relative = f"packages/x86_64/{name}/packages.adb"
        dest = output / "packages/x86_64" / name
        dest.mkdir(parents=True)
        for path in files:
            shutil.copyfile(path, dest / path.name)
        url = f"{site_url}/{relative}"
        # Base contains essential system packages. Keep it available but
        # don't enable it in the suggested application-only source list.
        repositories.append(f"# {url}  (optional base feed)" if name == "base" else url)
        rows.append(f'<li><a href="{html.escape(relative)}">{html.escape(name)}</a> ({count} APK)</li>')
        summary.append({"name": name, "packages": count, "index": relative})
    (output / "keys").mkdir()
    (output / "keys/public-key.pem").write_bytes(pem)
    (output / "repositories.list").write_text("\n".join(repositories) + "\n")
    (output / "build.json").write_text(json.dumps({
        "libc": "glibc", "architecture": "x86_64", "source_commit": source_commit,
        "config_sha256": hashlib.sha256(config.encode()).hexdigest(),
        "run_url": run_url, "feeds": summary,
    }, indent=2) + "\n")
    (output / "index.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>ImmortalWrt glibc APK 软件源</title><h1>ImmortalWrt glibc APK 软件源</h1>'
        '<p><strong>仅适用于本仓库构建的兼容 x86_64 glibc 固件。</strong>'
        '与官方 musl 固件或其他不兼容构建的软件包不可混用。'
        '仅建议按需更新非系统软件包，不要批量升级核心系统或内核模块。</p>'
        f'<p>源码提交：<code>{html.escape(source_commit)}</code> · '
        f'<a href="{html.escape(run_url, quote=True)}">构建记录</a></p>'
        '<ul>' + "".join(rows) + '</ul>'
        '<p><a href="repositories.list">软件源列表（base 默认注释）</a> · '
        '<a href="keys/public-key.pem">签名公钥</a> · '
        '<a href="build.json">构建信息</a></p></html>\n',
        encoding="utf-8",
    )
    size = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
    require(size <= MAX_SITE_BYTES, "Final Pages site exceeds 1 GB")
    print(f"Prepared {len(feeds)} feeds, {sum(n for _, _, n in feeds)} APKs, {size} bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--site-url", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--run-url", required=True)
    args = parser.parse_args()
    try:
        prepare(args.source.resolve(), args.output.absolute(), args.public_key,
                args.site_url, args.source_commit, args.run_url)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"APK publication failed: {exc}\n")


if __name__ == "__main__":
    main()
