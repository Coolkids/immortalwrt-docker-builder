# ImmortalWrt Docker Builder

独立的 ImmortalWrt 编译环境项目。本地 Docker 和 GitHub Actions 共用同一个 Dockerfile 与容器编译入口。

> **兼容性声明：本仓库默认编译并发布 x86_64 glibc 版 ImmortalWrt 固件与 APK 软件包。官方 OpenWrt/ImmortalWrt 默认使用 musl，两者的 C 库 ABI 不同，APK 不可混用。** 即使 CPU 架构相同，也必须使用针对兼容固件构建的库和软件包。仓库中的 musl 配置仅用于单独构建固件，不会发布到 glibc 软件源。

## 项目结构

- `Dockerfile`: Ubuntu 26.10 编译环境
- `build.sh`: 本地编译入口
- `scripts/container-build.sh`: 容器内编译入口
- `scripts/prepare-apk-pages.py`: 校验并整理签名 APK 软件源
- `configs/`: 编译配置文件
- `.github/workflows/build.yml`: 手动触发的 GitHub Actions 工作流

## 配置文件

将配置文件放在 `configs/`，例如：

```text
configs/full_glibc_config
```

配置文件需要符合源码仓库的 `./tool.sh build <config-file> --docker --ccache` 接口要求。

如果使用 OpenWrt 新增的 Rust Toolchain Options，建议在配置中选择 Prebuilt Rust toolchain，以避免在容器内执行 Rust Bootstrap 时产生不必要的宿主机依赖。

## 本地编译

依赖：Docker、Git。

```bash
chmod +x build.sh
./build.sh configs/full_glibc_config
```

默认源码仓库为 `https://github.com/Coolkids/immortalwrt.git`，默认分支为 `master`。

指定分支：

```bash
SOURCE_REF=openwrt-24.10 ./build.sh configs/full_glibc_config
```

指定其他仓库：

```bash
SOURCE_REPO=https://github.com/Coolkids/immortalwrt.git \
SOURCE_REF=master \
./build.sh configs/full_glibc_config
```

复用已有源码目录：

```bash
SOURCE_DIR=/data/immortalwrt \
./build.sh configs/full_glibc_config
```

首次运行会构建本地镜像；后续复用镜像。需要强制重新构建镜像：

```bash
PULL_IMAGE=1 ./build.sh configs/full_glibc_config
```

固件输出在源码目录的 `bin/targets/`，独立 feed 的 APK 和索引位于 `bin/packages/x86_64/<feed>/`。

## GitHub Actions

在 Actions 页面手动运行 `ImmortalWrt Docker Build`，填写：

- `source_repo`: 源码仓库，例如 `Coolkids/immortalwrt`
- `source_ref`: 分支、标签或 commit
- `config_file`: 本 Builder 仓库中的配置文件路径，例如 `configs/full_glibc_config`
- `publish_packages`: 是否自动发布 APK 软件源，默认开启；仅默认源码仓库、master 分支与 full_glibc_config 的 main 工作流可以更新公开软件源。

构建结果以 Artifact 上传。

工作流使用 GitHub-hosted `ubuntu-26.04` 作为 Docker 宿主机，真正的编译依赖安装在 `ubuntu:26.10` 容器内。因此不依赖 GitHub Runner 是否原生提供 Ubuntu 26.10。

如果源码仓库是私有仓库，需要创建有读取权限的 PAT，并在 workflow 中配置 `SOURCE_REPO_TOKEN` secret。

## GitHub Pages APK 软件源

- 软件源主页（首次部署成功后）：https://coolkids.github.io/immortalwrt-docker-builder/
- 软件源路径：`https://coolkids.github.io/immortalwrt-docker-builder/packages/x86_64/<feed>/packages.adb`
- 软件源列表：主页下的 `repositories.list`；包含本次编译实际生成的 feed，base 默认以注释形式提供。
- 签名公钥：主页下的 `keys/public-key.pem`；匹配本仓库固件的签名公钥。
- 构建信息：主页下的 `build.json`，记录源码 commit、架构、libc、配置哈希及 Actions 链接。

### 发布方式

首次使用前，在仓库 **Settings → Pages → Build and deployment → Source** 中选择 **GitHub Actions**。之后运行默认的 `ImmortalWrt Docker Build` 并保持 `publish_packages` 开启即可。编译成功后自动收集 `bin/packages/x86_64/` 下的独立 feed，保留原始签名 `packages.adb` 和对应 APK，由 GitHub Actions Pages 部署更新整个站点。不会将固件、`bin/targets/` 中的 core/kmod 包或私钥发布到 Pages。固件 Artifact 照常上传。

发布脚本使用编译实际生成的 `.config` 验证 glibc、APK、签名与架构，并用同一构建生成的 host APK 工具、仅使用配置的公开密钥验证索引和每个 APK。编译失败、签名校验失败、索引缺失、无应用 feed 或超过 GitHub Pages 1 GB 站点限制时，不部署新站点，现有软件源保持不变。musl 配置、其他源码分支或关闭发布开关的构建仅保留固件 Artifact，避免覆盖此 glibc 软件源。

### 在兼容 glibc 固件中使用

先检查固件确实为同一架构、兼容的本仓库 glibc 构建，并且已经信任对应 APK 签名公钥（使用 firmware 内置的可信公钥；不要关闭签名验证）。不要保留或混用官方 musl 软件源。根据实际要更新的软件选择对应的 feed，写入 `/etc/apk/repositories.d/customfeeds.list`；例如：

```text
https://coolkids.github.io/immortalwrt-docker-builder/packages/x86_64/packages/packages.adb
https://coolkids.github.io/immortalwrt-docker-builder/packages/x86_64/luci/packages.adb
```

以主页实际提供的 feed 列表为准。base 包含核心系统依赖，默认不建议加入应用更新列表。注意：同为 glibc 也不代表跨 OpenWrt 版本、不同 ABI 或不同构建的 APK 完全兼容。

```sh
apk update
apk upgrade <软件包名>
```

仅针对需要的非系统应用按包名升级。不要执行全量 `apk upgrade`、强制安装不兼容依赖或升级内核/kmod、libc、busybox 等核心组件；系统和内核更新请重新构建固件并 sysupgrade。Pages 软件源会随下一次成功编译替换，不是历史版本存档。

## 重要说明

1. `tool.sh` 必须位于 ImmortalWrt 源码仓库根目录。
2. 本项目按 `./tool.sh build <配置文件路径> --docker --ccache` 调用，不修改你的原有构建脚本。
3. `bin/targets/` 是默认固件收集目录；如果你的 `tool.sh` 修改了输出目录，需要同步调整 workflow 的 Artifact 路径。
4. GitHub Actions 已配置 ccache；`build_dir` 和 `staging_dir` 不跨任务缓存，避免不兼容的增量构建产物。
5. 容器启动时检查目录所有权，然后使用与宿主 UID/GID 相同的 builder 用户执行编译。
6. Ubuntu 26.10 容器提供独立的 glibc 用户空间；不会升级或替换宿主机 glibc。
7. 目标 GCC 版本由 ImmortalWrt 自身配置决定；容器中的系统 GCC 是 Host 编译器。
