# 对人民币

一次看完常用外币兑人民币，以及黄金（元/克）。给每天要查很多货币对、又不想一个页面一个页面刷的人用。

这是网页应用，不是原生 iPhone App。手机自己用 Safari 打开就行，不依赖电脑，也不用同一 Wi‑Fi，更不用越狱或每 7 天重签。

## 能做什么

- 默认显示：美元、澳元、新西兰元、欧元、日元、黄金，以及英镑、港币
- 现价、涨跌和 7 / 30 / 90 日走势
- 日元按 100 计价；黄金按元/克（国际现货折算）
- 可勾选更多货币，只存在你这台手机上

外汇数据来自 [Frankfurter](https://www.frankfurter.app/docs/)（央行参考价）。黄金来自公开国际金价接口，再按美元兑人民币换成元/克——不是工行账户金，但手机端可直接访问。

## 在 iPhone 上单独用

先把 GitHub Pages 指到 `docs/`（仓库 Settings → Pages → Deploy from a branch → `main` / `/docs`）。发布后地址一般是：

`https://vincentssssssss.github.io/JobsRSS/`

然后：

1. 用 **Safari** 打开（不要用微信内置浏览器）
2. 分享 → **添加到主屏幕**
3. 以后点图标就能一次看完全部汇率；有蜂窝网络即可，不必连电脑

下拉可刷新。

## 在 Mac 上用

Safari 打开同一地址，「文件」→「添加到程序坞」。本地预览：

```bash
./scripts/serve.sh
# 或: python3 -m http.server 8080 --directory docs
```

打开 http://127.0.0.1:8080

## 在 Cloud Agent 上预览（不占本机内存）

仓库已配置 `.cursor/environment.json`：Cloud 会话启动后会自动在 **8080** 起静态服务。

1. 用 **Cloud** 打开本仓库的 Agent
2. 在 Agents Window 打开 **Forwarded Ports**（插头图标），确认 `8080` 已转发（可开 Auto-Forward）
3. 本机浏览器打开：**http://127.0.0.1:8080**

手动启动（若未自动起）：

```bash
./scripts/serve.sh
```

说明：这是会话内预览，不是常驻公网 VPS；会话空闲回收后服务会停。正式给手机用仍走 GitHub Pages。

## 说明

- 这是可打开的网址，不是挂在你电脑局域网里的服务；只有知道地址的人会去用。
- 若一定要完全离线的原生 App，需要安装 Xcode，并用付费 Apple 开发者账号装到手机。
