# 远期方向

> 给谁看：要决定下一步做什么的人和 AI。回答：还没排期的方向有哪些、各自要解决什么、做之前要满足什么。

这里不是承诺；决定要做时写成 [requirements.md](../requirements.md) 里的需求。每个主题一篇，索引如下。

| 主题 | 方向 |
|---|---|
| [视频分类和画面处理](video-processing.md) | 视频按画面证据分三类处理；AutoSlides Extractor 和 Yanhekt 预制的边界；版面判断和找屏幕页分两遍解码；翻页规则的样本视频 |
| [画面、音频提取和必剪转录](audio-and-bcut.md) | 区分重复提取、同集并行、跨集准备和必剪多集并发；实施前的验证条件 |
| [画面和讲解合写：哪些幻灯片内容值得写](summary-writing-quality.md) | 真实课程对照；规则六和写全检查是否让总结逐页复述、补空话 |
| [不同通道的总览图密度](image-density-by-channel.md) | 能开原图和只能收附件的通道各用什么拼图密度，按通道实测 |
| [网页 AI 的自动化](web-ai.md) | DeepSeek 网页版暂停；未来 ChatGPT、Gemini 网页对话的前提 |
| [看完总结后追问](follow-up-questions.md) | 在单元窗口里接着原对话提问；用量和要定的事 |
| [来源时间点和正文分开](source-timestamps.md) | 来源时间点单独存，正文旁显示可点击的时间标签 |
| [跨视频的总结](cross-video.md) | 合集总结和学习提纲的去向；只留单集里看不出的东西 |
| [自定义模板和对总结的要求](custom-requirements.md) | 自定义模板、对总结的额外要求撤下后的去向 |
| [分单元写开的对话太多和中断恢复](summary-state-and-cost.md) | 改状态流转减少对话数；本地状态足以恢复整个总结过程、换写法接着写；跨对话越界条目的顺序搬移回合 |
| [代码签名](code-signing.md) | 安装包暂不签名，等可用的签名途径 |
| [补齐测试盲区、依赖审计和契约加固](testing-and-security.md) | 按风险补 `Run` 编排等测试；依赖审计门禁；IPC 和通道 JSON 契约检查 |
