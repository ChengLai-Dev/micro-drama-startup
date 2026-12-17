# B站营销号常用 BGM 合集（23 首）

- 来源：B站 BV11URtBRETx《短剧营销号最常用的20首催泪神曲合集，听完一整天，跟着哼两句台词》
- 链接：https://www.bilibili.com/video/BV11URtBRETx
- 获取日期：2026-12-14
- 获取方式：yt-dlp 拉取 B站音频流（30280，AAC ~78kbps），经 ffmpeg 重封装修复后转 mp3（LAME q4）

## 曲目清单

| # | 曲目 |
|---|---|
| 01 | Time Back - Bad Style |
| 02 | Paris - Else |
| 03 | Caravan - A_Hisa |
| 04 | Intro - The xx |
| 05 | 幻昼 - Shirfine |
| 06 | Trip - Axero |
| 07 | You - Approaching Nirvana |
| 08 | Despair - LookedatHerFore |
| 09 | A Little Story - Valentin |
| 10 | （Candy_Wind 曲目） |
| 11 | Asphyxia - 逆时针向 |
| 12 | Sakura Tears - Snigellin |
| 13 | Astronomia - Tony lgy |
| 14 | Spring In My Step - Silent Partner |
| 15 | Refrain - Anan Ryoko |
| 16 | Summertime |
| 17 | （CMJ 曲目） |
| 18 | Nothing To Fear - Dexter Britain |
| 19 | Here We Are Again |
| 20 | Tassel - Cymophane |
| 21 | La Vie Ne Ment Past |
| 22 | MELANCHOLY - White Cherry |
| 23 | The Right Path - Thomas Greenberg |

（第 10、17 首的中文标题在控制台显示为乱码，以文件名为准）

## 版权提醒

这些是商业版权音乐（各原作者/发行方所有），从 B站音视频流取得：
- 仅可用于个人试听、学习、风格参考
- 用于视频发布/商用前，必须向版权方或授权平台获得同步授权
- 剪映/抖音素材库内的同名曲目按其平台协议使用

## 技术备注

B站 DASH fMP4 音频流时间戳结构特殊：ffmpeg 直接解码只输出第一段（约 5 秒）。必须先
`ffmpeg -i in.m4a -map 0:a -c copy fixed.m4a` 重封装，再转码，才能得到完整时长。
