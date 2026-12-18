# 八字分析报告

程序计算历法与干支关系，模型逐篇撰写正文，程序统一排版标题、卡片、虚岁与结语。可单独出篇，也可合为一份带目录的离线网页与 A4 PDF。

| 篇名 | 章节 | 行文重心 |
| --- | ---: | --- |
| 整体分析报告 | 6 | 强弱、喜忌、空亡、冲合、十神、神煞与六项综合解读 |
| 大运分析报告 | 1 | 十步大运逐卡直述，突出当前运与下一步运 |
| 事业分析报告 | 5 | 月柱与职场倾向、三步运、事业攻略、求财与行动 |
| 学业分析报告 | 5 | 文星、学习态度、两步运、学科与备考 |
| 姻缘分析报告 | 5 | 配偶星与夫妻宫、两步运、红线牵引、正缘与婚后 |
| 财运分析报告 | 5 | 正偏财、库与财源、三步运、财富攻略、风险及行动 |

## 在对话中使用

在当前仓库让支持本地文件的模型按 [SKILL.md](SKILL.md) 生成报告。例如“按这里的新流程，给这张盘做财运和事业两篇，导出网页和 PDF”。对话模型可直接撰稿，无需单独配置接口。四柱、出生地点、查询时刻以当次输入为准。

## 命令行

Python 3.10 以上，在仓库根目录运行。示例为虚构输入。

~~~powershell
python -m pip install -r requirements.txt
python -m scripts.report prepare -d "1995-04-16 15:25" -g 女 --as-of 2026-12-17 --only 财运 -o "命主档案/示例一"
~~~

- 不传 --only 生成六篇的写作请求。可传 --only "事业,财运"。姻缘也接受“婚姻”。
- 出生时刻一律以北京时间输入。可传 -l 城市名或 --longitude 东经做真太阳时校正。两者都不传时使用标准北京时间。夏令时歧义由 --dst clock 或 --dst standard 消除。
- --as-of 接受日期或日期时间，日期按北京时间零时，省略取当前时间。报告题名下统一显示“命主”，无需提供姓名或网名。
- 每批使用新目录。facts.json 为排盘和取用依据，manifest.json 为篇目与标识。requests 下每个文件是可直接使用的两条模型消息，已包含该篇独立的风格要求、柱位和篇章清单。

**prepare 完成后还没有正文。** 有两种撰稿途径。

在当前对话内，模型依每篇请求将完整 JSON 对象写入同批 replies 下的同名文件。_chart 取自该请求，段落键、类型、条数依请求所列。之后运行以下命令。

~~~powershell
python -m scripts.report check "命主档案/示例一"
python -m scripts.report render "命主档案/示例一" --pdf
~~~

如已选择独立模型服务，也可运行 generate 完成撰写、校验与排版。它会向指定的 Chat Completions 地址发送该盘四柱、性别、年龄、查询时间及岁运等信息。仅在允许向该服务传送这些资料时使用。远程服务需 HTTPS，并预先设置环境变量 BAZI_API_KEY。命令不记录密钥，遇到已通过的篇目会跳过。

~~~powershell
python -m scripts.report generate "命主档案/示例一" --endpoint "http://127.0.0.1:8000/v1/chat/completions" --model "实际模型名" --pdf
~~~

服务须支持 JSON 对象输出，并允许容纳完整请求和单篇约七千字的上下文。--repairs 取 0 至 3，默认首稿有硬错误时允许一次改稿。服务异常后可重跑同一命令继续。默认不访问任何远程服务。

## 导出与复核

成品在工作目录下的“成品”文件夹。每篇各有 HTML 和 Markdown，多篇另出合订本。--pdf 使用本机 Edge 或 Chrome 打印，可用 --browser 指定路径。网页样式和图形全部内嵌，发送单个 HTML 即可离线阅读。audit.json 记录篇幅、栏目、称谓与需复核的项目。调整提示词、命盘或结构后另建批次，避免把上次的稿件排到新盘。

[提示词](prompts/report/system.md) · [推理依据与局限](references/report.md) · [栏目与篇幅](scripts/report/layout.py) · [篇章校验](scripts/report/edition.py) · [正文事实校验](scripts/report/claims.py)

手机长图用 --images，每篇单独生成一张 780 像素宽的 PNG。长图需要 Playwright 和对应的 Chromium，已安装时可直接运行第三行。

~~~powershell
python -m pip install playwright
python -m playwright install chromium
python -m scripts.report render "命主档案/示例一" --images
~~~

可选安装 PyMuPDF 后再导出 PDF，程序会按实际印出的位置添加篇章和十步大运书签。运行 python scripts/pack_skill.py 可生成独立包 output/bazi-analysis.skill。包内仅含新入口、提示词、新引擎、版式、说明、许可和实际用到的公式及打印函数，不包含用户资料与报告。打包不会更改已安装的全局版本。

~~~powershell
python -m unittest discover -s tests
~~~

样本来自同一张命盘的六个专题，可直接观察篇章、措辞和部分判断。不同命盘的取用规则仍须用更多独立原件核对。程序中的强弱、喜忌和岁运解释用于传统文化娱乐，不代表真实事件概率。

仅需排盘时，运行 prepare 后查看工作目录下的 facts.json 即可。
