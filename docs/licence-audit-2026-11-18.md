# 许可核验：最高风险首批 12 条（2026-11-18）

## 核验口径与结果

- 核验时间：2026-11-18，Asia/Shanghai；这些读取发生在 UTC 的 2026-11-17。`license_checked` 统一记录 **2026-11-17（UTC）**，与 UTC CI 的未来日期检查兼容，不把日期写到尚未发生的 UTC 日。
- 范围：审计队列原来风险评分为 4 的前 12 条，均曾声明「CC0、可商用、免署名」。读取第一方许可、FAQ 或明确标许可的素材页；搜索结果摘要不作为核验依据。
- 结果：12 条均获得可引用的第一方许可证据；**Quaternius 改为逐包 CC0/QAL 混合**，**KayKit 和 3dicons 收窄到已核实的具体免费范围**，而非替整站背书。
- 核验记录从 **31/221 增至 43/221**；缺记录 backlog 从 **190 降至 178**。不增删资源。
- 「核验」指本次读取到站方的许可声明，不保证第三方上传者拥有全部权利，也不保证未来条款不变；不是法律意见。
- 下载账号要求另行取证。可匿名读取页面不等于可匿名下载文件。6 条没有完成下载流程验证，改为 `signup: unknown`；没有冒充免注册下载实测。

修改记录位于 [3D 类数据](../data/3d-assets.json) 和 [图形类数据](../data/graphics-icons.json)。以下引文为当次读取的原文短摘录；省略号表示省略了其他句子，不是新许可。

## 1. Poly Haven

**许可来源：** https://polyhaven.com/license

> Our assets are all licensed as CC0
>
> including commercial work
>
> You do not need to give credit

**账号来源：** https://polyhaven.com/

> No paywalls or signup required

**范围与修改：** 保留 CC0 / 免署名 / 可商用 / 免注册。补核验日期与来源。许可限于素材，网站 Logo、示例渲染和文字不是同一个许可对象。[Vaults](https://polyhaven.com/vaults) 的暂时提前访问付费墙与公开素材的 CC0 许可分开记录。

> locked some new collections of assets behind a temporary paywall

## 2. ambientCG

**许可来源：** https://docs.ambientcg.com/license/

> All ambientCG assets … Creative Commons CC0 1.0 Universal License
>
> even for commercial purposes
>
> You don't need to give credit

**账号实证：** 从[官方素材页](https://ambientcg.com/view?id=PavingStones036)取得 https://ambientcg.com/get?file=PavingStones036_1K-JPG.zip ，匿名 GET 跳转至官方页面提供的下载 CDN。无 Cookie / Authorization / Cookie jar；请求 Range `bytes=0-511`，响应 **206**、`application/zip`，`Content-Range: bytes 0-511/9354813`，读取 **512 字节**，ZIP magic `50 4b 03 04`。未下载整包。

**范围与修改：** 保留四项现有判断，补核验记录。[Patreon 权益](https://docs.ambientcg.com/patreon-rewards/)的提前访问、批量下载便利与公开免费素材分开，不把会员服务说成全部免费。

## 3. Kenney

**许可来源：** https://kenney.nl/support

> all game assets on the asset pages are public domain licensed (CC0)
>
> even in commercial projects
>
> Attribution is not required.

**账号实证：** [Mini Characters](https://kenney.nl/assets/mini-characters)提供 “Continue without donating...” 流程。按官方 JS 调用 `/download-link/6173736574732f6d696e692d63686172616374657273`：不带 Cookie / Authorization，带公开页面的 Referer 和 Origin，返回 **200 JSON** 和临时签名 URL。该 URL 的匿名 GET 返回 **200**、`application/zip; charset=UTF-8`，`Content-Disposition: attachment; filename="kenney_mini-characters.zip"`，前四字节是 ZIP magic。服务器忽略 Range；客户端只 `read(512)` 后关闭，未下载全部 4,024,187 字节。

**范围与修改：** 保留四项现有判断，补核验记录。CC0 判断针对素材页面上的游戏素材，不泛指工具、游戏或其他商品。临时签名 URL 不存为 `license_source`；复核须从单品页重新获取。All-in-1 产品价格页读取失败，本次不补价格结论。

## 4. cgbookcase

**许可来源：** https://www.cgbookcase.com/textures

> The textures are published under the CC0 1.0 license … without giving credit.

该页链接的 [CC0 官方说明](https://creativecommons.org/publicdomain/zero/1.0/)明确允许商业用途。

**账号证据：** [Birch Bark 01](https://www.cgbookcase.com/textures/birch-bark-01)的匿名流程到达[下载确认页](https://www.cgbookcase.com/textures/thanks?t=BirchBark01_4K.zip&r=4&u=BirchBark01)：

> Your download will begin shortly.

这只支持无需账号进入下载流程，不能证明文件请求无需认证。进一步读取其[官方下载模块](https://www.cgbookcase.com/_app/immutable/nodes/12.B_lR1wRB.js)，代码把文件参数拼到 `https://cgbookcase-volume.b-cdn.net/t/`。对真实 [BirchBark01_4K.zip](https://cgbookcase-volume.b-cdn.net/t/BirchBark01_4K.zip)发起无 Cookie / Authorization 的匿名 GET（Range 0–511）返回 **403、text/html**，未取得 ZIP magic；加官网 Referer / Origin 后仍然 403。只读取最多 512 字节错误内容，未保存文件。不能判定是 CDN 访问限制、防盗链还是下载服务问题，**不能把 403 解释成必须注册**。

**范围与修改：** 保留 CC0 1.0 / 免署名 / 可商用，补核验记录；下载账号要求改为 **unknown**。描述收窄到已证实的 **PBR 贴图**，删除没有取得证据的 HDRI / 3D 资产扩展。Patreon 整库 Google Drive 访问与逐个免费贴图分开。

## 5. 3D Textures.me

**许可来源：** https://3dtextures.me/about/

> All textures on this site are licensed as CC0.
>
> You can use the textures for any purpose, including commercial.
>
> You do not need to give credit or attribution…

> All the textures are free but you will have to download them … one by one.

**下载边界：** [Wall Brick Terracotta 002](https://3dtextures.me/2026/02/04/wall-brick-terracotta-002/)链接的 Google Drive 文件夹匿名可读，返回 200 与文件夹标题，但这不是文件下载成功的证据。本页区别免费版本与赞助者高分辨率 / 源文件。[整库说明](https://3dtextures.me/2017/12/02/news-and-updates/)写道：

> This library will be exclusive to paying supporters on Patreon.

**修改：** 补 CC0 核验日期与来源；保留商用、免署名；`signup` 改为 **unknown**。备注保留逐个免费下载与付费整库 / 高分辨率的区别，不把付费便利误当许可费。

## 6. KayKit

**许可来源与新入口：** https://kaylousberg.com/game-assets/dungeon-remastered

> Free for personal and commercial use, no attribution required. (CC0 Licensed)

[Forest Nature Pack](https://kaylousberg.com/game-assets/forest-nature-pack)另有 FREE / EXTRA 层，并有相同 CC0 说明。[Complete KayKit Collection](https://kaylousberg.com/game-assets/complete-kaykit-collection)是另一项付费合集，不属于本条目免费范围。

**修改：** 保留名称 KayKit，但入口和描述收窄到 **Dungeon Remastered 免费层**，补该页面的核验记录；保持 CC0 / 免署名 / 可商用。其他素材包、付费扩展或合集不在此条目范围。

**访问障碍：** 作者 itch.io 首页及具体下载页 fetch 失败；官方自有网站条款可读，但未完成匿名下载流程。因此 `signup` 改为 **unknown**；不是把网络障碍解释成“必须注册”，也不删除资源。

## 7. Quaternius

**现行许可来源：** https://quaternius.com/license.html

Quaternius Asset License (QAL) v1.0，页面注明更新时间 2026-08-28：

> personal, educational, and commercial games … with no credit required.
>
> You just can't resell or redistribute the assets themselves as assets.
>
> No attribution is required.

完整条款第 3 节禁止把原始或修改后的资产作为独立资产、包、stock、模板等再分发，即使免费分发也不允许；完成的游戏、视频等 Product 可商业分发。第 7 节说更新不追溯适用于此前按早期版本取得的资产。**不据此声称过去的 CC0 授权被撤销。**

**混合许可实证：**

- [Characters – Fantasy Races](https://quaternius.com/packs/charactersfantasyraces.html)：`License QAL`。
- [Ultimate Nature Pack](https://quaternius.com/packs/ultimatenature.html)：`License CC0`。
- [Downtown City MegaKit](https://quaternius.com/packs/downtowncitymegakit.html)：`Free to use in personal, educational and commercial projects. (CC0 License)`，并区分免费部分和付费全量 / 工程。

**修改：** `license: CC0 / Quaternius Asset License (per pack)`；`license_family: mixed`；`contains_cc0: true`。两种已读取许可均允许项目商用且免署名，保持对应字段；明确 QAL 再分发限制及免费 / 付费层差异。下载入口出现弹窗 / itch.io，但未取得文件响应，`signup` 改为 **unknown**。

## 8. Open HDRI

**许可来源：** https://openhdri.org/license

> All HDRI maps provided by Open HDRI are released under the CC0 (Creative Commons Zero) license
>
> including both personal and commercial projects
>
> without any cost or attribution requirement

同一页另写：

> ethical use requires acknowledging that these maps were created and made publicly available by Open HDRI if you are presenting them as part of your portfolio or distribution.

**修改与保留歧义：** 保留页面明确的 CC0 / 商用 / 无需署名声明并补核验记录，但备注披露该页对作品集 / 再分发的来源承认要求及冒称原创限制。**不隐藏两段措辞的张力，也不自行裁决后一段的法律效力**；涉及这些用途仍须读取原文。

**账号证据：** [首页](https://openhdri.org/)明确 “No login.” 和 “Everything is free, with no ads or accounts.”；[Sunlit Castle Fountain](https://openhdri.org/h/sunlit-castle-fountain)提供公开 EXR 直链与 CC0 标签。保留免注册；未下载 1.43 GB 文件。

## 9. 3dicons

**许可来源：** https://3dicons.co/about

> released under a Creative Commons CC0 license initially … the initial version is free to use for personal and commercial projects

**新入口：** [V1 collection](https://3dicons.co/collection/b68cf8-v1)明确 `license CC0`，并列 122 icons / 1464 renders；[Notebook](https://3dicons.co/icons/628100-notebook)也标 CC0。

**修改：** 保留名称 3dicons，入口和描述限定到 **最初的 V1 CC0 合集**。删除原先无依据的“5,000+ rendered icons”，补核验记录。不能把最初版本的条款扩展到 [Pro / 编辑器](https://3dicons.co/pro)或后续合集。

**账号障碍：** 作者 Gumroad 下载页 fetch 失败，官网链接的 Notion FAQ 只返回壳页面；原始资产下载账号要求未核实，`signup` 改为 **unknown**。公开图片预览不是完整资产下载证据。

## 10. Humaaans

**许可来源：** https://www.humaaans.com/

> CC0 Free for commercial or personal use
>
> CC0 Public DomainLicense

免署名来自其明确采用的 [CC0](https://creativecommons.org/publicdomain/zero/1.0/)，不是另找到一句站方“no attribution”。

**修改：** 保留原始插画库的 CC0 / 免署名 / 可商用，补核验记录；明确另链的 Blush 编辑器 / 会员服务不是原始库许可。

**账号障碍：** Download 指向作者 Gumroad 产品，跳转后 fetch 失败，无法确认成品下载流程。`signup` 改为 **unknown**，不据按钮或公开预览判定免注册。

## 11. Open Doodles

**许可来源：** https://www.opendoodles.com/about

> copy, edit, remix, share, or redraw these images for any purpose without restriction under copyright or database law (CC0 license)

[首页](https://www.opendoodles.com/)同时明确：

> Free for Commercial and Personal Use. No need to credit, license, or anything.

**账号实证：** 首页原始 SVG 下载链接 [ballet.svg](https://opendoodles.s3-us-west-1.amazonaws.com/ballet.svg)匿名 fetch 返回 **200、完整 SVG**，不是登录页。

**修改：** 保留四项判断，补核验记录；注明原始插画与 Blush 编辑器 / 会员服务分开。

## 12. Openclipart

**许可来源：** https://openclipart.org/share （与 https://openclipart.org/faq 返回相同 FAQ）

> We use the Creative Commons Zero 1.0 Public Domain License every time an artist uploads a piece of clipart
>
> there is no need to cite Openclipart
>
> you may use all clipart from Openclipart even for unlimited commercial use

**来源风险：** FAQ 另提醒：

> The pd_issue tag is added when there is a doubt on the provenance or the licensing … that requires investigation.

**账号实证：** [Allosaurus](https://openclipart.org/detail/357783/allosaurus)提供下载入口；[SVG 文件](https://openclipart.org/download/357783/allosaurus.svg)匿名 fetch 返回 **200、完整 SVG**，含 CC0 元数据。登录提示针对收藏、评论、上传 remix，不是该下载。

**修改：** 保留四项判断，补核验记录。描述改为“站方政策下 CC0 的社区上传库”，备注提醒 `pd_issue` 及第三方权利；统一政策不等于逐件来源无瑕疵保证。

## 共同边界

[CC0 官方说明](https://creativecommons.org/publicdomain/zero/1.0/)仍提醒商标、专利、隐私、肖像等第三方权利及不得暗示作者背书。本批没有逐件审查全部素材的来源，也没有完整下载全部库。

无法完成的 6 项下载账号核验：3D Textures.me、KayKit、Quaternius、3dicons、Humaaans、cgbookcase。它们的**官方许可声明已读到**，所以许可字段可补日期；账号字段独立保持未知。这两种状态不应混淆。

本批只更改本地数据、说明和派生输出；未提交、推送或部署。线上 GitHub Actions 是否执行正常仍未在本次验证范围内。
