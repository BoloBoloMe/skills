# codebase-map 汉化构建手册

三子命令 (`build`/`serve`/`stop`) 的操作入口见 [SKILL.md](SKILL.md); 本文只记录前端汉化构建链, 服务根铺设, 升级流程与实测坑. 仅在宿主机手动使用.

- **锁定版本**: 前端 `vis-2.9.1`, 分析端镜像 `docker.io/codecharta/codecharta-analysis:2.3.0` (以 manifest digest `sha256:6402a87f...` 核对).

## 1. 目录布局 (`~/.agents/codebase-map/`)

- `cache/src/` 与 `cache/run-latest/`: 上游克隆, `node_modules` 与最近一次构建报告/截图 (`build-zh.sh` 维护, 整体替换, 约 1GB 不入库).
- `serve-root/`: 前端产物与数据副本 `<库名>-<8位路径哈希>.cc.json` (`stage.py` 铺设).
- `state.json` 与 `logs/`: 三子命令服务状态与日志. 删整目录即放弃实例与副本, 复原须先重跑 `codebase-map.py build`, 如需汉化界面再跑 `build-zh.sh` + `stage.py frontend`.

## 2. 汉化构建与铺设

```bash
bash <skill 目录>/tools/build-zh.sh          # 默认 vis-2.9.1; 无 playwright 可设 CC_SMOKE_PYTHON="uv run --with websockets python"
uv run python <skill 目录>/tools/stage.py frontend        # 前端产物 -> serve-root/
uv run python <skill 目录>/tools/stage.py data <库>/.codebase-map/cc.json
```

- `build-zh.sh` 执行克隆 -> `npm ci` -> 三通道词表替换 -> `npm run build` -> 无头浏览器渲染冒烟 (冒烟失败即构建失败; 产物逐字节幂等). `--check` 的 `未使用词条` 与 `未命中` 是升级探针.
- `stage.py` 用复制而非软链 (CSP `self` 要求数据与 `index.html` 同源同目录). 查看页面一律用 `serve`, 勿用 `uv run python -m http.server 8090` 抢占默认端口.

## 3. 分析端底层命令 (已由 `build` 封装)

```bash
podman pull docker.io/codecharta/codecharta-analysis:2.3.0
podman run --rm --network=none --userns=keep-id -v <目标库>:/proj:ro -v <输出目录>:/out \
  docker.io/codecharta/codecharta-analysis:2.3.0 ccsh dependencyparser /proj -o /out/deps.cc.json -nc
podman run --rm --network=none --userns=keep-id -v <目标库>:/proj:ro -v <输出目录>:/out \
  docker.io/codecharta/codecharta-analysis:2.3.0 ccsh unifiedparser /proj -nc -o /out/metrics.cc.json
podman run --rm --network=none -v <输出目录>:/out \
  docker.io/codecharta/codecharta-analysis:2.3.0 ccsh merge /out/metrics.cc.json /out/deps.cc.json -o /out/merged.cc.json -nc
```

3D 城市默认面积=`rloc`, 高度/颜色=`complexity`; 层号 `level` 位于 dependency lens, 仅在官方`依赖`视图查看 (勿用 `?height=level`).

## 4. 升级与词表 (`i18n/`)

升级时改 `tools/build-zh.sh` 的 `CC_TAG` 重跑, 用 `CC_ROOT=<cache>/src/visualization/app uv run python <skill 目录>/tools/scan-candidates.py ts|lit` 挖掘新文案补入 TAB 分隔三本词表 (`zh.txt` 模板, `zh-ts.txt` TS 字面量用 `⟦0⟧` 占位, `zh-lit.txt` HTML 绑定字面量; 术语单一译法). 升级首要关注 `patch-package` 的 `echarts-wordcloud` 补丁冲突; 不跑上游文本单测, 以渲染冒烟为准.

## 5. 实测已知坑

1. **词表键原样拷贝**: 含 HTML 实体 (`&hellip;`) 或尾随空格的键须直接从报告复制; 同一键多命中已核对同义并全替换.
2. **场景文件含中文枚举**: 汉化版导出的场景文件含中文布局/排序名, 与官方英文版不互通.
3. **非 HTTPS 无 checksum**: 局域网 HTTP 访问时不计算大文件校验和 (上游限制).
4. **rootless podman 必带 `--userns=keep-id`**: 否则写宿主挂载目录报权限拒绝.
5. **冒烟样例条件渲染**: 合成冒烟样例无 domain lens / packages 数据, 对应页签与层级段不显示属预期.
