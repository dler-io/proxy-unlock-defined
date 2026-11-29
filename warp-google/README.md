# Google / Gemini 专用域名清单

[`domains.list`](domains.list) 可用于给 Google 搜索、YouTube、Gemini 和 Google Health 移动接口指定 WARP 出口。该清单独立于 [服务目录](../docs/catalog.md)，可以单独加载。出口选择和规则优先级由使用端决定

```text
https://raw.githubusercontent.com/dler-io/proxy-unlock-defined/main/warp-google/domains.list
```

## 覆盖范围

| 类别 | 覆盖 |
| --- | --- |
| Google 搜索 | Google 官方搜索域名的 2026-10-28 快照，以及 Gemini 页面引用的 11 个搜索别名 |
| YouTube | 主站、短链接、隐私增强嵌入播放器、Kids 和视频重定向主机 |
| Gemini | 网页、分享、App 唤起、AI Studio、预览，以及部分企业版接口 |
| Google Labs | 精确匹配 `labs.google`，覆盖该主机上的 Project Genie 等页面，不匹配其子域 |
| Google Health（原 Fitbit） | 移动 API 的 Fitbit 主机名按精确域名匹配；Google 登录、账号关联和公开 Health API 由已有后缀覆盖 |
| 共享 API | `+.googleapis.com` 涵盖 Gemini 相关接口，也会匹配同一父域下的其他 Google API |

搜索域名逐项列出，来源见 [Google 搜索域名列表](https://www.google.com/supported_domains)。额外的 11 个别名为 `google.co.im`、`google.co.je`、`google.com.ai`、`google.com.cn`、`google.com.tn`、`google.gp`、`google.hk`、`google.ms`、`google.ng`、`google.tk`、`google.vg`，来自 Gemini 页面响应的 `script-src`

Gemini 网页和 AI Studio 由 `+.google.com` 覆盖，分享和 App 唤起分别由 `+.gemini.google`、`+.gemini.app.google` 覆盖。预览域名和企业接口参照 [SafeContentFrame 说明](https://bughunters.google.com/blog/beyond-sandbox-domains-rendering-untrusted-web-content-with-safecontentframe)与 [Gemini Enterprise 网络文档](https://docs.cloud.google.com/gemini/enterprise/docs/private-ui-access)

### Google Health 的匹配边界

2026-11-29 逐项查询时，清单中的 14 个 Fitbit 别名均指向 `fitbit-pa.googleapis.com`，其中 8 个也见于 [Netify 的 Fitbit 主机记录](https://www.netify.ai/resources/domains/fitbit.com)。oix-server 按请求域名或 TLS/QUIC SNI 匹配，不按 DNS 别名的目标匹配，因此仅有 `+.googleapis.com` 会漏掉这些请求

[Android 旧版实测](https://www.accc.gov.au/system/files/1%2C000%20Mobile%20Apps%20in%20Australia%20%E2%80%93%20Appendix%20F%20App%20Analysis%20Data%2C%20AppCensus_0.pdf)记录了 `android-cdn-api.fitbit.com`；[iOS 同步时的 DNS 记录](https://www.reddit.com/r/Adguard/comments/lcae2b/)包含 `iphone-api.fitbit.com`、`iphone-cdn-api.fitbit.com`、`iphone-cdn-client.fitbit.com` 和 `web-api.fitbit.com`。这些是历史客户端记录，不是当前版本的完整抓包。[Google 说明](https://support.google.com/googlehealth/answer/17055092) Coach 会用 IP 判断国家，但统一接口出口不代表账号具备使用资格

[`www.fitbit.com/in-app/today`](https://developers.google.com/health/universal-app-links) 是系统唤起 App 的链接，不据此把整个网站送往 WARP。`health.google`、Fitbit 社区和共享静态资源也不在此次范围内。旧版 Fitbit Web API [已停用](https://developers.google.com/health/about)，不以旧开发者文档作为添加 `api.fitbit.com` 的依据

## 与服务清单搭配

- [Google 服务清单](../services/Google.list)覆盖通用 Google 业务，[AI 服务清单](../services/AI.list)也收录部分有地区限制的 Google AI 服务。在 oix-server 中，给 AI 服务配置 `disable-fallback: true` 后，同时命中两份清单的域名交给 AI 出口，出口不可用时请求失败。比如 `cloudcode-pa.googleapis.com` 由 [Antigravity 清单](../services/Antigravity.list) 维护并自动并入 AI 清单，普通 Google 搜索仍可经 WARP
- 本清单保留 Google 通用分流；[`warp-youtube`](../warp-youtube/README.md) 以 `+.googlevideo.com` 覆盖视频域名，由面板的「YouTube 后台播放兼容」账户设置控制，不设独立节点开关
- 共享图片、字体、内容托管和证书域名沿用使用端的其他规则。本清单保留 `redirector.googlevideo.com`，继续按 Google 规则处理；其他视频 CDN 域名由 YouTube 清单维护，`mail.google.com` 等子域仍会被 `+.google.com` 覆盖

直接修改 `domains.list`，保持域名逐行排序。运行 `python3 scripts/check.py` 单独校验该清单的格式和重复项
