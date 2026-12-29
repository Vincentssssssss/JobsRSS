# 对人民币（exchange_rate）

一个纯静态的小页面，一次看完常用外币兑人民币的价格和走势，另外附带金价。适配 iPhone Safari 和 Mac 浏览器，可以“添加到主屏幕”当成 App 打开，断网时显示上次缓存的数据。

- 线上地址：<https://vincentssssssss.github.io/exchange_rate/>
- 数据来源：汇率来自 [Frankfurter](https://frankfurter.dev)（`api.frankfurter.dev`），金价来自 `api.gold-api.com`。两者都由浏览器直接请求，没有后端，也不需要任何密钥。

## 本地预览

```bash
python3 -m http.server 8000
```

然后打开 <http://localhost:8000/>。

## 发布（GitHub Pages）

在仓库 Settings → Pages → Build and deployment 中：

- Source：Deploy from a branch
- Branch：`main`，目录 `/ (root)`

推送到 `main` 后一两分钟内会自动更新线上页面。

## 离线缓存

`sw.js` 里的缓存名都以 `exchange-rate-` 开头，激活新版本时只清理这个前缀下的旧缓存。`vincentssssssss.github.io` 下的所有项目站点（比如 JobsRSS）共用同一个浏览器 origin，缓存是互相可见的，所以不要改成清理全部缓存。改了页面资源后，把 `CACHE` 的版本号加一即可让用户拿到新版本。

## 来历

这个页面最初放在 [JobsRSS](https://github.com/Vincentssssssss/JobsRSS) 仓库的 `docs/` 目录里，和职位看板共用同一个 Pages 站点。2026 年 12 月拆成独立仓库，原有提交历史一并迁移了过来。
