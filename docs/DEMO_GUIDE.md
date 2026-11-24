# 本地交互预览

需 Python 3.9 或更新版本。预览只监听本机。

```sh
python -m venv .venv
# Windows Powershell 请使用 .venv/Scripts/python.exe 代替以下 python
python -m pip install -r requirements.txt
python -m growth.server --port 3000 --import-package examples/generic-demo.zip examples/service-demo.zip
```

打开 http://127.0.0.1:3000。总览可切换产品与服务示例。打开门户，查看不同主题、字段、语言与阿拉伯语 RTL。在任一站点提交使用虚构联系方式的测试询盘，通过中文后台核对。

导入行业资料时，打开后台的「方案导入」，选择内层 ZIP，预检后点击「导入为草稿站点」。数据库默认位于 `.runtime/preview.sqlite3`。用 `--db` 参数给每套演示指定独立文件。
