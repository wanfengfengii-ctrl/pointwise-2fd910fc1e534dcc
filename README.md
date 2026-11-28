# 槐树里剧场点阵提示服务

节目编辑提交按拍安排的提示，场务审定屏上可显示的字形。播控值班员开场、领显、换库和查单。散场后，场记按实际屏上出现的顺序封存场册，并核对未实显的发行行。

需要 Python 3.11 标准库。服务仅绑定本机。首次打开指定库时建立结构，重开保留已有数据。样例位于 `samples/day.json`，由调用方显式提交。

```sh
python3 -B -m control.http_service --db theatre.sqlite --port 8765
python3 -B check_project.py
python3 -B -m tests.test_workday
```

回归入口由物化平台提供。演示使用自己的临时数据库和本机端口。演示中的场册记录来自该次 HTTP 业务调用。

## 请求与回读

请求体和响应为 UTF-8 JSON。JSON 对象的键无顺序要求。点阵按从上到下的二进制字符串数组表示，例如 `["10","01"]`。每位对应一格。行号从 1 起，槽号和字符位置从 0 起。拍、行号与槽号使用 JSON 整数。标识使用非空字符串，查询参数需要 URL 编码。

| 请求 | 输入和结果 |
| --- | --- |
| `POST /audit` | 提交 `revision`、`profile` 和 `glyphs`，可带 `sheet` 做用字覆盖审查。规格含 `id`、`rows`、`slots`、`glyph_rows`、`glyph_cols`、`builtins`，其中 `builtins` 将单字符映射为点阵。每项自定义字形含 `char`、`slot` 和 `pixels`，未申报槽为空。返回审定版、整张槽表及覆盖位置。 |
| `GET /audit?revision=F` | 读取审定版。 |
| `POST /freeze` | 提交 `id`、`revision` 和 `sheet`。节目含 `program` 和 `cues`，提示含 `name`、`beat`、`row`、`text`。可显式给 `beat_range` 的两个闭端点，省略时由首末提示确定。域内空拍不重复上一拍动作。同拍同行同文归并，异文返回冲突拍和行。 |
| `GET /freeze?id=V&beat=2` | 读取冻版或指定拍。省略 `beat` 时返回整版。 |
| `POST /show_ops` | `action` 为 `open` 时带 `show`、`screen`、`sheet`、`profile`。初装核实后返回场次、当前字库及其生效轮次。`action` 为 `issue` 时带 `show`、`screen`、`issue`、`beat`，返回原发行及当次可证实的逐行结果。 |
| `POST /change` | 提交 `show`、`screen`、`op` 和已审 `target`。以同号同参续办或复领。返回 `pending`、`completed` 或业务 `rejected`。 |
| `GET /readback?show=S&screen=P&kind=issue&op=I` | `kind` 可用 `issue`、`change`、`steps`、`snapshot`、`show`。前三项需要 `op`。`steps` 按换库动作顺序返回独立提交后的实际槽表、行引用及可见像素。`snapshot` 显示当前实况。 |
| `POST /close_show` 与 `GET /close_show` | POST 带 `show`、`screen`、`op` 确认封存。GET 使用同名查询参数回领场册。 |

实显首执含物理行、有序文本、实际像素、发行所用字库、轮次及实际序号。字符引用中，整数是可编程槽，单字符字符串是内置字形。重复领原执时保留上述内容与序号。多行发行显示各行证据，全部实显才返回 `displayed`。空拍返回 `empty`。失答或已有部分行时可返回 `pending`。新含自定义字形的发行在换库待查时先返回 `change_pending`，原号可以等核实后提交。换库待查时，纯内置行照常办理。过期自定义行的首次受理返回 `stale_font`，已成立首执可复领。换库无合法路径时返回 `no_safe_path`，槽与在屏行均保持。

`pending` 与已登记操作的业务 `rejected` 通过 HTTP 200 返回，以便按原号查询。无效请求用 `error` 和定位字段返回 HTTP 400，找不到记录返回 404，身份冲突或尚无法开始的操作返回 409。封存遇到未查实截面保留开场状态。成功场册将实显原序与未显行分列，重开后可用原封存号读取。关场后原首执仍可领取。
