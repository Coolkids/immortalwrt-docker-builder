# ImmortalWrt Docker Builder

独立的 ImmortalWrt 编译环境项目。本地 Docker 和 GitHub Actions 共用同一个 Dockerfile 与容器编译入口。

## 项目结构

- `Dockerfile`: Ubuntu 26.10 编译环境
- `build.sh`: 本地编译入口
- `scripts/container-build.sh`: 容器内编译入口
- `configs/`: 编译配置文件
- `.github/workflows/build.yml`: 手动触发的 GitHub Actions 工作流

## 配置文件

将配置文件放在 `configs/`，例如：

```text
configs/full_glibc_config
```

配置文件需要符合你自己的 `tool.sh docker-build <config-file>` 接口要求。

如果使用 OpenWrt 新增的 Rust Toolchain Options，建议在配置中选择 Prebuilt Rust toolchain，以避免在容器内执行 Rust Bootstrap 时产生不必要的宿主机依赖。

## 本地编译

依赖：Docker、Git。

```bash
chmod +x build.sh
./build.sh configs/x86_64.config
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

固件输出在源码目录的 `bin/targets/`。

## GitHub Actions

在 Actions 页面手动运行 `ImmortalWrt Docker Build`，填写：

- `source_repo`: 源码仓库，例如 `Coolkids/immortalwrt`
- `source_ref`: 分支、标签或 commit
- `config_file`: 本 Builder 仓库中的配置文件路径，例如 `configs/full_glibc_config`

构建结果以 Artifact 上传。

工作流使用 GitHub-hosted `ubuntu-24.04` 作为 Docker 宿主机，真正的编译依赖安装在 `ubuntu:26.10` 容器内。因此不依赖 GitHub Runner 是否原生提供 Ubuntu 26.10。

如果源码仓库是私有仓库，需要创建有读取权限的 PAT，并在 workflow 中配置 `SOURCE_REPO_TOKEN` secret。

## 重要说明

1. `tool.sh` 必须位于 ImmortalWrt 源码仓库根目录。
2. 本项目按 `./tool.sh docker-build <配置文件路径>` 调用，不修改你的原有构建脚本。
3. `bin/targets/` 是默认固件收集目录；如果你的 `tool.sh` 修改了输出目录，需要同步调整 workflow 的 Artifact 路径。
4. GitHub Actions 的 `dl` 缓存已配置；`build_dir` 和 `staging_dir` 不跨任务缓存，避免不兼容的增量构建产物。
5. 容器以 root 运行，避免 OpenWrt 构建流程中的权限问题。本地生成文件可能属于 root。
6. Ubuntu 26.10 容器提供独立的 glibc 用户空间；不会升级或替换宿主机 glibc。
7. 目标 GCC 版本由 ImmortalWrt 自身配置决定；容器中的系统 GCC 是 Host 编译器。
