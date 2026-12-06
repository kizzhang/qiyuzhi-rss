# 奇遇志 RSS

小红书等平台可以填写这个公开订阅地址：[奇遇志 RSS](https://kizzhang.github.io/qiyuzhi-rss/feed.xml)。[查看最近一次自动更新](https://github.com/kizzhang/qiyuzhi-rss/actions/workflows/publish.yml)。

你照常在小宇宙上传节目。Apple 目录收录单集后，生成器会把它写入 `feed.xml`，保留单集原来的 GUID、发布时间、简介和完整音频地址。节目音频由小宇宙提供，封面、主播名和节目短简介保存在 `generate.py` 里。

## 在自己的 GitHub 账号上线

1. 建一个专用的公开仓库，将本包解压后的内容放进仓库根目录，一并提交隐藏目录 `.github/workflows`。在仓库的 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。
2. 在 **Actions → Update podcast RSS → Run workflow** 运行一次。成功后，打开仓库 **Settings → Pages**，在显示的站点地址末尾加上 `/feed.xml`；如果站点地址已经以斜杠结尾，直接加 `feed.xml`。
3. 工作流计划每小时第 23 分钟检查 Apple。上游验证失败时这次部署会停止，已上线的文件会继续提供服务。GitHub 的调度可能延迟，公开仓库长时间没有活动时需要在 Actions 中重新启用定时工作流。

有平台需要通过邮件认领时，可在 **Settings → Secrets and variables → Actions → Variables** 设置 `PODCAST_OWNER_EMAIL` 并重新运行。填写用于收验证码、也适合公开展示的邮箱，它会写入公开 RSS。

## 本地运行或使用自己的服务器

使用 Python 3.9 或以上运行 `python generate.py`，更新同目录的 `feed.xml`。在自有服务器上可以定时运行 `python generate.py --output /path/to/public/feed.xml`，让 Web 服务通过固定 HTTPS 地址发布该文件。可用环境变量 `FEED_URL` 指定这个最终公开地址。

## 接入现有节目

Apple 保持读取小宇宙原源。新源从 Apple 公开目录读取最近最多 200 集，跟随目录中的增删，无法补入仅在小宇宙出现的共创单集。首次换源时在目标平台核对节目、选定原合集，并检查第一期缺失的节目能否播放。各平台对自建域名和既有专辑换源的支持，以后台或运营答复为准。
