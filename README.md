# Antigravity (`agy`) 后台偷跑大量上传流量排查与根治指南

> **TL;DR**：如果你在 macOS 上使用 Antigravity (`agy`) + Clash（Clash Verge / FlClash / Mihomo）TUN 模式时，发现代理后台出现**上传流量远大于下载流量**（一天莫名其妙跑掉 **20~50 GB 纯上传**），大概率是 `agy` 后台的 `play.googleapis.com` 遥测日志上报模块陷入了死循环重传，并且**绕过了 Fake-IP 直接连接 Google 真实 IP**。
>
> **根治方法**：在代理中**同时开启 TLS 域名嗅探（`sniffer`）+ 顶部拦截 `DOMAIN,play.googleapis.com,REJECT` + 断开旧连接**，实测 5 秒上传直接从 `+3,566 KB` 暴降到 `+4.4 KB`（下降 **99.9%**），完全不影响正常对话与上网。

---

## 一、异常症状

代理统计倍率 = `1`，但上传流量极度反常（上传是下载的 7~12 倍）：

| 日期 | 下载流量 | 上传流量 | 说明 |
| :--- | ---: | ---: | :--- |
| Day 1 | 5.62 GB | **40.84 GB** | 正常使用 + 后台常驻 |
| Day 2 | 2.35 GB | **27.35 GB** | 正常使用 + 后台常驻 |
| Day 3 早晨 | ~0.01 GB | **2.00 GB+** | 一夜未对话，唤醒后 `play.googleapis.com` 自行狂传 |

---

## 二、排查过程与根因定位

### 1. 用 `nettop` 定位进程
在 macOS 终端查看各进程实时累计上传字节数：
```bash
nettop -P -L 1 -J bytes_in,bytes_out | sort -t, -k3 -nr | head -n 20
```
实测结果：
- 代理核心（`verge-mihomo`）：上传 **`1.60 GB`** / 下载 `4.4 MB`
- `agy` 进程：上传 **`1.59 GB`** / 下载 `3.4 MB`
- 5 秒实时增量：`agy` 以 **`550~700 KB/s`** 的恒定速度狂传（24 小时 ≈ 47~60 GB）

### 2. 用 `lsof` + `nettop` 定位到单条 Socket
```bash
lsof -nP -i -a -p <agy_PID>
nettop -L 1 -p <agy_PID> -J bytes_in,bytes_out
```
发现一条关键异常连接：
```text
tcp4 198.18.0.1:55083 <-> 172.217.114.4:443   IN: 25 KB   OUT: 14.9 MB (不到2分钟)
```

### 3. 两个叠加的根本原因
1. **坏包无限重试**：`agy` 内置的 Google Clearcut 遥测日志上报模块（目标域名 `play.googleapis.com/log`），在长对话或休眠唤醒 / 切换代理断连后，容易触发「发送失败 → 不丢弃也不退避 → 每隔几秒把同一个大包重新上传」的死循环。
2. **绕过 Fake-IP，导致纯域名 `REJECT` 失效**：该上报模块跳过了 Clash 的 Fake-IP（`198.18.0.x`），直接拿着 Google 真实 IP（`172.217.x.x:443`）发起连接。如果 Clash **没有开启 `sniffer`（TLS 域名嗅探）**，Clash 只看到纯 IP，不会去匹配 `DOMAIN,play.googleapis.com,REJECT`，于是直接放行。

---

## 三、彻底根治方案（三层防护）

### 第 1 层：代理层根治（最核心，Clash Verge / FlClash / Mihomo 通用）

> **注意**：下面两步**缺一不可**！只加 `REJECT` 不开 `sniffer` 会被纯 IP 绕过！

#### ① 开启 TLS 域名嗅探（`sniffer`）
在 Clash Verge 的 **全局扩展覆写配置（`Merge.yaml`）**（完整模板见 [`clash/Merge.yaml`](clash/Merge.yaml)）中加入：

```yaml
sniffer:
  enable: true
  override-destination: true
  sniff:
    TLS:
      ports: [443, 8443]
    HTTP:
      ports: [80, 8080-8880]
      override-destination: true
```

#### ② 在前置规则最顶部拦截 `play.googleapis.com`
在当前订阅的 **前置规则（`prepend`）**（模板见 [`clash/rules-prepend.yaml`](clash/rules-prepend.yaml)）顶部加入：

```yaml
prepend:
  - DOMAIN,play.googleapis.com,REJECT
```

*(如果在「全局扩展覆写配置」中写，则使用 `prepend-rules:`：)*
```yaml
prepend-rules:
  - DOMAIN,play.googleapis.com,REJECT
```

#### ③ 重载配置并踢掉旧长连接（关键！）
1. 重载 Clash 配置（或重启 Clash 客户端）。
2. 进入 Clash **「连接（Connections）」** 页面，点击 **「关闭全部（Close All）」**，强制断开正在狂传的旧长连接，让新规则立即接管。

#### ④ FlClash 特别说明（实测避坑）
FlClash（如 `v0.9.4`）的图形设置面板里**没有直接提供 `sniffer` 开关**，且部分机场订阅自带 `DOMAIN-SUFFIX,play.googleapis.com,Google` 放行规则，导致最终生成的 `config.yaml` 默认 `sniffer.enable: false` 并直接放行遥测流量。推荐二选一处理：
- **方法 A（推荐，更新订阅不丢失）**：在 FlClash **「脚本（Scripts）」** 中新建并启用脚本，直接贴入 [`clash/flclash-script.js`](clash/flclash-script.js)。
- **方法 B（直接改当前订阅文件）**：在 `~/Library/Application Support/com.follow.clash/profiles/<你的订阅ID>.yaml` 中加入 `sniffer:` 配置段，并在 `rules:` 最顶部插入 `- DOMAIN,play.googleapis.com,REJECT` 与 `- DOMAIN-SUFFIX,play.googleapis.com,REJECT`，随后重启 FlClash 并在「连接」页面点「关闭全部」。

---

### 第 2 层：macOS 系统级兜底（换代理软件也能防）

将 `play.googleapis.com` 写入系统 `/etc/hosts`，只要程序走系统 DNS 就会直接秒拒，不依赖具体代理客户端：

```bash
echo "0.0.0.0 play.googleapis.com" | sudo tee -a /etc/hosts
```

*(注：若客户端使用 DoH 或硬编码 IP 绕过 `/etc/hosts`，仍需配合第 1 层的 `sniffer` + `REJECT` 彻底兜底。)*

---

### 第 3 层：日常使用习惯（省上下文上传流量）

除了 `play.googleapis.com` 的遥测 Bug，长对话里挂载大量高清图片/音频也会导致每轮工具调用重复上传上下文：
1. **做完一个任务及时新开对话**，或中途使用 `/compact` 压缩历史上下文。
2. **大图/音频/视频尽量放本地目录传路径**，避免直接拖进聊天框常驻上下文。
3. 长时间挂机后偶尔 `Cmd + Q` 彻底重启一次桌面端，清空内存中的重试队列。

---

## 四、5 秒自检与验收脚本

本仓库自带一个零依赖的 macOS 5 秒上传速率自测脚本 [`scripts/check_upload_5s.py`](scripts/check_upload_5s.py)，运行方式：

```bash
python3 scripts/check_upload_5s.py
```

### 实测修复前后对比

| 指标 | 修复前（未开 `sniffer`） | 修复后（`sniffer` + `REJECT`） |
| :--- | ---: | ---: |
| `agy` 5 秒上传增量（Clash Verge） | **`+3,566.6 KB`** (~713 KB/s) | **`+4.4 KB`** (~0.9 KB/s) |
| `agy` 5 秒上传增量（FlClash） | **`+909.0 KB`** (~181.8 KB/s) | **`+1.7 KB`** (~0.3 KB/s) |
| 代理核心 5 秒上传增量 | **`+3,580.3 KB`** | **`+15.8 KB`**（FlClashCore 降至 ~0） |
| **降幅** | — | **99.8% ~ 99.9%** |

---

## 五、常见疑问（避坑必看）

1. **拦掉 `play.googleapis.com` 有副作用吗？**
   - `play.googleapis.com` 是 Google 全家桶的遥测/诊断日志域名。在 Mac 上 `REJECT` 它**完全不影响 Antigravity 正常对话、Google 搜索、YouTube、Gmail 和 Chrome**。
   - 唯一注意：如果 Android 手机/模拟器共用同一套规则且需要使用 Google Play 商店，可能需要单独放行。

2. **`daily-cloudcode-pa.googleapis.com` 要不要拦？**
   - **千万不要拦！** 这是 Antigravity 正常对话与调用大模型的主 API 域名，拦掉后将无法正常聊天。正常聊天时产生几十 KB~几百 KB 流量是完全正常的。
