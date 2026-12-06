# 整册学术 PPT 模板适配

输入是真实模板、论文、可选的原始 PPT 和工作要求；输出是可编辑 PPTX、真实 PDF/PNG、逐页来源与样式记录。先辨认模板和内容，再适配整册。脚本处理可重复的文件操作，Agent 负责内容取舍、证据核对和实际页面检查。

依赖：Python 3.10+，`python-pptx>=1.0,<2`（依赖 lxml）、Pillow；预览需要 LibreOffice 或 Windows PowerPoint，PNG 需要 PyMuPDF。安装命令：`python -m pip install python-pptx Pillow PyMuPDF`。优先使用运行环境已有软件；缺少渲染器时保存 PPTX 并报告导出不完整。

```text
python slides.py inspect template.pptx template.json
python slides.py extract starting.pptx plan.json     # 有原稿时；提取结果需要审阅
python slides.py build plan.json refitted.pptx --template template.pptx
python slides.py render refitted.pptx previews
```

`example.json` 是纯合成示例，用自己的模板运行第三、四条命令即可。模板不随包分发；使用者应有其使用权。命令中的路径由调用方提供，不依赖作者电脑。

计划格式：顶层 `slides`、`required_slides`；每页必填 `title`，可填 `role`（cover/body/result/closing）、`body`（短句数组）、`notes`、`transition`、`seconds`、`evidence`（论文页/图/表）、`layout_index`（inspect 中的全局序号）、`footer`。`visuals` 是可选对象数组，也兼容单个 `visual`。支持图像 `{"type":"image","path":"figure.png","caption":"Fig. 2, PDF p.4"}`，表格 `{"type":"table","rows":[["组别","信号"],["A",12]]}`，柱/折线图 `{"type":"bar","categories":["A","B"],"series":[{"name":"信号","values":[12,18]}]}`。路径相对计划文件；需要手工定位时可给 `box: [左,上,宽,高]`，单位英寸。

原稿提取保留 `source_deck`、`source_sha256`、每页 `source_page`，并写出图片资源。构建前须补充论文证据并处理 `uncertainty`。提取不保证复原组合图几何、公式、复杂图表、动画和裁切意图；这些对象应通过原生编辑器保留和重排。常见图表接口不表示误差线或统计检验，不能用它替换含这些信息的原图。

模板适配使用全部母版下的版式和真实占位符，保留主题以及文字继承；内容区不足时在模板的实际版心内分栏。超长文本最多按模板字号有限缩小，仍放不下则记录警告，交给调用者换版式或精简内容。图片等比放入容器；表格/图表保持原生对象。模板示例页上的局部图案不会被自动搬到新页；若其为必需设计，需克隆示例页原位编辑。页脚与页码只复制模板已有文字的占位符，模板的特殊页脚/日期/编号规则仍需逐页核查。

构建报告 `<输出文件>.report.json` 记录模板/计划/原稿哈希、逐页源编号、母版与版式标识及哈希、字号、证据和待检查项。`render-report.json` 记录实际导出状态、文件和失败原因；导出有 120 秒上限，防止占满案例时间。几何溢出提示是近似检查，不能代替浏览真实预览。脚本不自动生成 `result.json`，由 Agent 按运行时原题字段填写。

旧提交 147698 的平台日志为 `ConnectRefused`、验证器退出码 125，平台标记 `evaluation_error`，没有有效评分。此类评测服务连接故障不能由作品代码保证消除。新版的本地复核范围见 [CHECKS.md](CHECKS.md)。
