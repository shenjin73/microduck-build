# 整机父仓库与增强版 Replica 子仓库

## 唯一日常项目入口

打开 `microduck-build`，不再在多个外部副本之间来回开发。

```text
microduck-build/                       父仓库：shenjin73/microduck-build
├── 3D-print/                         机械模型
├── working-docs/                     整机方案、记录
├── tools/                            整机工具
└── reference/microduck-replica/       子仓库：shenjin73/microduck-replica
```

Replica 以 submodule 管理，不再被父仓库忽略。其他 `reference/` 副本保持原来的
忽略规则。本次只做仓库归位，没有修改功能、运行全量测试或部署机器人。

## 当前选定的软件版本

- 子仓库 `origin`：`git@github.com:shenjin73/microduck-replica.git`。
- 子仓库 `upstream`：`https://github.com/fanhao375/microduck-replica.git`。
- 当前分支：`master`（我们的 fork，已合入语音增强）。
- 当前固定提交：`d958e81656cc165d07a45d8da229d36d6dd07ef4`。
- 定向CI：https://github.com/shenjin73/microduck-replica/actions/runs/46369418212 。

增强已合入我们 fork 的 `master`，`feature/voice-enhancements` 迁移分支已清理。
功能代码及CI配置与已通过定向测试的 `4687933` 相同，后续仅更新了管理文档。
submodule 的 `branch` 配置是手动更新时的参考，不代表自动追踪；真正固定的版本是
父仓库的 gitlink 提交。定向CI通过也不等于云端/真机验收通过。

## 修改代码与提交

### 机械、整机文档、工具

在父仓库提交对应文件，推送到 `shenjin73/microduck-build`。
不要顺便提交其他未完成的改动或本机敏感配置。

### Replica 软件源码

进入 `reference/microduck-replica`，先确认所在分支再修改。
新克隆的 submodule 通常处于 detached HEAD，开发前需切到自己的功能分支。

1. 子仓库提交增强，并推送到自己的 fork。
2. 只运行与任务相关的测试；范围外问题先记录并征求用户确认，不铺开修上游。
3. 确认整机要采用这个提交后，返回父仓库。
4. 在父仓库提交 `reference/microduck-replica` 的新 gitlink 并推送。

父仓库记录子仓库提交号，不替子仓库提交源码，也不把所有源码再复制一份。
未提交的子仓库改动不会随着父仓库提交自动上传。

## 克隆或拉取整机项目

首次克隆：

```bash
git clone --recurse-submodules git@github.com:shenjin73/microduck-build.git
```

已有父仓库在确认本地改动已妥善处理后：

```bash
git pull --ff-only
git submodule update --init --recursive
```

这样获取的是父仓库选定的提交。不要默认使用 `git submodule update --remote`，
也不要用 `--force` 覆盖未提交改动。同步上游的新代码需要另行比较、测试和批准。

## 临时副本与备份

- 原 `microduck-replica-enhanced` 独立 clone 已移入子仓库；其全部本地分支和Git历史保留。
- 原 `microduck-build-replica` 是父仓库的旧 worktree。确认干净后用 `git worktree remove`
  正常移除；旧分支/提交仍保留，不是删除历史。
- 原上游参考副本整体备份到 `local/backups/replica-layout-*/reference-original`，包括
  原 `.git`、未跟踪及被忽略内容。备份不是开发目录，`local/` 不上传GitHub。
- 无用的迁移及维护分支已清理，Replica fork 只保留 `master`。未合并的调查历史仅存于
  本机 `local/backups/studio-ci-investigation-*.bundle`，不作为开发版本，也不上传GitHub。
