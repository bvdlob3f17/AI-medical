# 知问健康 · AI Medical

[**打开公众体验版**](https://bvdlob3f17.github.io/AI-medical/) · [体验报告图解](https://bvdlob3f17.github.io/AI-medical/#report) · [观看家庭血压视频](https://bvdlob3f17.github.io/AI-medical/#pressure) · [预览 MaaS 管理台](https://bvdlob3f17.github.io/AI-medical/#maas-gallery)

集成多模态健康咨询、连续追问、智慧导诊和模型管理的工程项目。当前版本 **1.1.1**，仅供虚构案例演示和工程验证，尚未完成临床验证。请勿提交真实身份、联系方式、患者资料或医疗影像。

![知问健康公众体验版](tools/preview.png)

## 两种运行方式

| 能力 | 公众体验版 | 本机完整应用 |
| --- | --- | --- |
| 问诊 | 四个固定案例、问诊小结 | 文字、语音、报告、图片、视频抽帧及连续对话 |
| 导诊 | 从导诊引擎导出的两轮选答，可回退、跳过和重新体验 | 选科、接续完整导诊、医院查询与模拟挂号 |
| 知识 | 四组本地图解、视频及引用链接 | 本地知识维护、可选联网检索与来源展示 |
| 管理 | 五个只读界面截图 | 模型接入、实时与批量推理、用量、数据集、训练、评测及安全策略 |

公众体验版在浏览器内执行预设分支。网页不提供资料上传、自由输入、真实挂号、管理登录或付费模型调用。访问外部参考资料时会打开来源网站。

## 在 Windows 运行完整版

准备 Git、[uv](https://docs.astral.sh/uv/) 以及 Node.js 22.12+ 和 npm。以下命令适用于全新检出，在 PowerShell 中运行。保留两个子项目的同级目录关系。

```powershell
git clone https://github.com/bvdlob3f17/AI-medical.git
Set-Location .\AI-medical\多模态问诊
uv python install 3.12 3.13
uv venv --python 3.13 ..\智慧导诊\backend\.venv
uv pip install --python ..\智慧导诊\backend\.venv\Scripts\python.exe -r ..\智慧导诊\backend\requirements.windows.lock.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Rebuild
```

首次运行会下载依赖和离线语音模型，构建两套前端并启动两个本机服务。以后直接运行 `start.ps1`，停止使用 `stop.ps1`。本地引导及快速选科无需云端密钥。

- [问诊](http://127.0.0.1:8017/) 和 [智慧导诊](http://127.0.0.1:8018/) 可从同一浏览器接续。
- [MaaS 管理台](http://127.0.0.1:8017/admin.html) 的管理员密钥首次运行生成在 `多模态问诊/var/maas/admin.key`。请妥善保管。
- 云端能力按需在本机配置。参考 [问诊模板](多模态问诊/.env.example) 和 [导诊模板](智慧导诊/backend/.env.example)。只在私有环境中设置实际密钥。启用第三方接口可能产生费用。
- 仓库不包含模型权重、个人配置、运行数据库、日志、问诊记录或虚拟环境。请勿把两个本机端口直接暴露到公网。

## 代码与文档

| 目录 | 内容 |
| --- | --- |
| [多模态问诊](多模态问诊/) | 患者端、MaaS 后端及管理台、知识库、压测与运维工具 |
| [智慧导诊](智慧导诊/) | 导诊引擎、医院与模拟挂号服务、接续接口、设计文档及测试 |
| [docs](docs/) | 仅供 GitHub Pages 发布的静态文件 |
| [tools](tools/) | 公众体验素材生成与浏览器回归测试 |

[系统说明](多模态问诊/README.md) · [导诊联调](多模态问诊/docs/08-一体化导诊与性能验收.md) · [MaaS 验收](多模态问诊/docs/10-MaaS模型服务与训练验收.md) · [医院内网试点及上线前检查](多模态问诊/docs/PILOT.md) · [回复耗时测量](多模态问诊/docs/REPLY-LATENCY.md)

## 更新公众体验

GitHub Pages 从 `main` 分支的 `/docs` 发布。以下命令从仓库根目录运行。生成器仅取仓库内指定知识条目、固定素材和虚构选科分支。变更知识库或导诊规则后请重新生成和审核，再提交更新。

```powershell
.\智慧导诊\backend\.venv\Scripts\python.exe tools\build_demo.py
.\多模态问诊\.venv\Scripts\python.exe -m playwright install chromium
.\多模态问诊\.venv\Scripts\python.exe tools\check_demo.py
.\多模态问诊\.venv\Scripts\python.exe tools\check_demo.py --url https://bvdlob3f17.github.io/AI-medical/
```

浏览器测试覆盖桌面与手机宽度，检查选科分支、图解、视频播放、来源链接、后台截图和请求范围。公开发布前须单独复核截图及素材，确保没有密钥、患者信息和内部数据。
