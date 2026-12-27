"""Strategies of the backtester under /api/backtest/strategies: the list, one's own files with their versions, checking a text (backtesting/strategies/library.py).

Shapes: Library, StrategyFile, FileVersions, CheckAnswer of the pages contract (frontend features/backtest/contract.ts). What a person can do
something about is refused with {detail, errors: [{field, message}]}: 422 with ``problem`` (and all of them in ``problems``) when a text has an
error; it is then kept as the draft of its file; 409 with ``current`` when the file is no longer the version the edit began from; 403 when own code is
switched off or this is the demo; 404; 413; 429 when every place for running code is taken.

A GET never runs a file of a person and never writes. Older routes that stay: GET /strategies, GET /strategies/{id}/source, POST /strategies/upload,
DELETE /strategies/custom/{filename}."""
import asyncio
import inspect
import itertools
import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, Set

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.api.backtest_shared import PlainBodies, _json_body, _user_error
from backend.language import Answer
from backtesting.saved_texts import strategy_text
from backtesting.service import UserError
from core.texts import current, english, msg

router = APIRouter(route_class=PlainBodies)
MAX_BODY = 2_000_000                  # bytes; a file has at most library.MAX_SOURCE letters
_FILENAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.py)?")
_NAME_OF_A_FILE = msg("策略文件名只允许字母、数字和下划线")


class StrategyUploadModel(BaseModel):
    filename: str = Field(..., description="文件名 (如 my_strategy.py)")
    code: str = Field(..., description="Python 源码")


def _library():
    """The module is loaded with the first request that needs it."""
    from backtesting.strategies import library
    return library


def _say() -> Callable[[str], str]:
    """The language of the comments in code that is written for the person."""
    return english if current.get() == "en" else str


def _warm(kind: str) -> None:
    """Somebody is writing code: the process that will run it is started now, so that the first run does not wait for it."""
    if kind == "code" and _library().code_allowed():
        from backtesting import sandbox
        sandbox.warm()


async def _body(request: Request) -> Dict[str, Any]:
    if int(request.headers.get("content-length") or 0) > MAX_BODY or len(await request.body()) > MAX_BODY:
        raise UserError(msg("内容太长了"), 413)
    body = await _json_body(request)
    if not isinstance(body, dict):
        raise UserError(msg("请求体必须是 JSON 对象"))
    return body


def _source(body: Dict[str, Any], *more: str) -> Dict[str, Any]:
    """The SourceBody in a request that may have only ``more`` beside it."""
    unknown = sorted(set(body) - {"kind", "code", "rule", *more})
    if unknown:
        raise UserError(msg("不认识的字段 {name}", name=unknown[0][:60]), 422, [{"field": unknown[0][:60], "message": msg("不认识的字段 {name}", name=unknown[0][:60])}])
    try:
        json.dumps(body, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:                 # half of a character, as a cut emoji leaves it
        raise UserError(msg("里面有读不出来的字符，请重新输入那一行")) from None
    return {name: body[name] for name in ("kind", "code", "rule") if name in body}


def _words(body: Dict[str, Any], name: str, label: str, required: bool = True) -> str:
    value = body.get(name)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or required and not value.strip():
        raise UserError(msg("{label}不能为空", label=label), 422, [{"field": name, "message": msg("{label}不能为空", label=label)}])
    return value.encode("utf-8", "replace").decode("utf-8")


async def _answer(make: Callable[[], Any], status: int = 200) -> Answer:
    """What ``make`` returns, worked out beside the event loop, or its refusal."""
    try:
        return Answer(status_code=status, content=await asyncio.to_thread(_told, make))
    except UserError as exc:
        return _user_error(exc)
    except _Refusal as refusal:
        return Answer(status_code=refusal.status, content=refusal.content)


class _Refusal(Exception):
    def __init__(self, status: int, content: Dict[str, Any]):
        super().__init__(status)
        self.status, self.content = status, content


def _told(make: Callable[[], Any]) -> Any:
    library = _library()
    try:
        return make()
    except library.LibraryError as exc:
        content = {"detail": exc.args[0], "errors": []}
        if isinstance(exc, library.Refused):
            content.update(problem=exc.problem, problems=exc.problems, errors=[{"field": "rule" if exc.problem["kind"] == "rule" else "code", "message": exc.args[0]}])
        elif isinstance(exc, library.Conflict):
            content.update(current=exc.current)
        elif isinstance(exc, library.NotAllowed):
            content.update(errors=[{"field": "code", "message": exc.args[0]}])
        raise _Refusal(exc.status, content) from None
    except RecursionError:
        raise UserError(msg("请求体嵌套太深")) from None
    except Exception as exc:
        from backtesting.sandbox import Busy
        if isinstance(exc, Busy):
            raise UserError(msg("现在同时运行的代码太多，请等几秒再试"), 429) from None
        raise


# ================================================================== #
#  The write page
# ================================================================== #

@router.get("/strategies/library", summary="全部方法: 预设、示例和自己的策略")
async def get_library():
    """Library. ``templates`` (additive): what a new strategy can begin from, [{id, name, text, rule, code}]."""
    def listed():
        from backtesting import history
        from backtesting.strategies import indicators, listing, templates
        return {"items": listing.items(history.last_runs()), "code": _library().code_switch(), "indicators": indicators.listed(),
                "templates": templates.listed(_say())}
    return await _answer(listed)


@router.post("/strategies/check", summary="检查一段代码或一条规则, 不保存")
async def check_strategy(request: Request):
    """CheckBody -> CheckAnswer. With ``load`` code is also loaded in its own process, where own code is allowed."""
    try:
        body = await _body(request)
        source, load = _source(body, "load"), body.get("load") is True
    except UserError as exc:
        return _user_error(exc)

    def check():
        _warm(source.get("kind"))
        return _library().check(source, load=load, say=_say())
    return await _answer(check)


@router.post("/strategies/files", summary="新建策略", status_code=201)
async def create_file(request: Request):
    """NewFileBody -> StrategyFile. An error in the text refuses it, and nothing is kept. A name that is taken gets a number: the answer has it."""
    try:
        body = await _body(request)
        source = _source(body, "name", "note")
        name, note = _words(body, "name", msg("名字")), _words(body, "note", msg("备注"), required=False)
    except UserError as exc:
        return _user_error(exc)

    def create():
        library = _library().open_library()
        return library.create(_free(name.strip(), {item["name"] for item in library.items()}), source, note)
    return await _answer(create, 201)


def _free(name: str, taken: Set[str]) -> str:
    """``name``, or the first of "name 2", "name 3" … that no other strategy has: two of one name cannot be told apart in a list."""
    return next(found for found in itertools.chain([name], (f"{name} {number}" for number in itertools.count(2))) if found not in taken)


@router.get("/strategies/files/{file_id}", summary="打开自己的策略")
async def get_file(file_id: str):
    def read():
        found = _library().open_library().read(file_id)
        _warm(found["kind"])
        return found
    return await _answer(read)


@router.put("/strategies/files/{file_id}", summary="保存自己的策略")
async def save_file(file_id: str, request: Request):
    """SaveFileBody -> StrategyFile."""
    try:
        body = await _body(request)
        source = _source(body, "base_sha256", "note")
        base, note = _words(body, "base_sha256", msg("修改前的版本（base_sha256）")), _words(body, "note", msg("备注"), required=False)
    except UserError as exc:
        return _user_error(exc)
    return await _answer(lambda: _library().open_library().save(file_id, _named_by_its_numbers(source, file_id), base, note))


def _named_by_its_numbers(source: Dict[str, Any], file_id: str) -> Dict[str, Any]:
    """A name the program gave goes with the numbers of the rule: 亏 8% 就走 is saved as 亏 12% 就走. One he typed stays."""
    from backtesting.strategies.spec import check_spec
    from core.rule_check.words import name_of
    rule = source.get("rule")
    kept = rule.get("name") if isinstance(rule, dict) else None
    spec = check_spec(rule)[0] if isinstance(kept, str) else None
    name = kept if spec is None else name_of(kept, spec)
    if name == kept or len(name) > 60:
        return source
    others = {item["name"] for item in _library().open_library().items() if item["id"] != file_id}
    return {**source, "rule": {**rule, "name": _free(english(name) if kept.isascii() else str(name), others)}}


@router.delete("/strategies/files/{file_id}", summary="删除自己的策略")
async def delete_file(file_id: str):
    """{deleted}. Saved runs stay as they are, each with the text it ran; the versions stay too."""
    def delete():
        _library().open_library().delete(file_id)
        return {"deleted": file_id}
    return await _answer(delete)


@router.delete("/strategies/files/{file_id}/draft", summary="丢掉没有保存成的那份内容")
async def delete_draft(file_id: str):
    """StrategyFile without its draft."""
    def forget():
        library = _library().open_library()
        library.forget_draft(file_id)
        return library.read(file_id)
    return await _answer(forget)


@router.get("/strategies/files/{file_id}/versions", summary="保存过的版本, 新的在前")
async def list_versions(file_id: str):
    """FileVersions; those of a deleted file too. ``runs``: the saved runs of each text."""
    def versions():
        from backtesting import history
        counts = getattr(history, "runs_by_source", dict)()
        found = _library().open_library().versions(file_id)
        return {"items": [{**item, "runs": counts.get(item["sha256"], 0)} for item in found["items"]]}
    return await _answer(versions)


@router.get("/strategies/files/{file_id}/versions/{sha256}", summary="一个版本的内容")
async def get_version(file_id: str, sha256: str):
    return await _answer(lambda: _library().open_library().version(file_id, sha256))


# ================================================================== #
#  Older routes
# ================================================================== #

def _examples() -> Dict[str, type]:
    from backtesting.strategies.examples import DualMaStrategy, RsiMeanReversionStrategy, SmaCrossStrategy
    return {"sma_cross": SmaCrossStrategy, "rsi": RsiMeanReversionStrategy, "rsi_mean_reversion": RsiMeanReversionStrategy, "dual_ma": DualMaStrategy}


def _classes(code: str) -> list:
    """The names of the strategies in a text, read and not run."""
    from backtesting.strategies import static_check
    return static_check.check(code).classes


@router.get("/strategies", summary="策略列表 (示例和自己的代码)")
async def list_strategies():
    def listed():
        strategies = [{"id": key, "name": strategy_text(cls.name), "class": cls.__name__, "parameters": dict(cls.parameters),
                       "description": strategy_text((cls.__doc__ or "").strip()), "builtin": True, "file": ""} for key, cls in _examples().items()]
        shelf = _library().open_library()
        if _library().code_allowed():
            for item in shelf.items():
                if item["kind"] == "code":
                    code, parts = shelf.read(item["id"])["code"], item["id"].split(":")
                    strategies.append({"id": item["id"], "name": item["name"], "class": parts[2] if len(parts) == 3 else next(iter(_classes(code)), None),
                                       "parameters": {param["key"]: param["default"] for param in item["params"]}, "description": item["summary"],
                                       "builtin": False, "file": f"{parts[1]}.py"})
        return {"strategies": strategies}
    return await _answer(listed)


@router.get("/strategies/{strategy_id}/source", summary="查看策略源码")
async def get_strategy_source(strategy_id: str):
    def source():
        cls = _examples().get(strategy_id)
        if cls is not None:
            return {"id": strategy_id, "name": strategy_text(cls.name), "class_name": cls.__name__, "source_code": Path(inspect.getfile(cls)).read_text("utf-8"),
                    "file_path": Path(inspect.getfile(cls)).name, "parameters": dict(cls.parameters), "description": strategy_text((cls.__doc__ or "").strip()),
                    "builtin": True}
        missing = _Refusal(404, {"detail": msg("策略不存在: {strategy_id}", strategy_id=strategy_id), "errors": []})
        if not _library().code_allowed():
            raise missing
        found = _library().open_library().read(strategy_id)
        if found["kind"] != "code":
            raise missing
        parts = strategy_id.split(":")
        return {"id": strategy_id, "name": found["name"], "class_name": parts[2] if len(parts) == 3 else next(iter(_classes(found["code"])), None),
                "source_code": found["code"], "file_path": f"{parts[1]}.py", "parameters": {param["key"]: param["default"] for param in found["params"]},
                "description": "", "builtin": False}
    return await _answer(source)


def _file_of(filename: str) -> str:
    if not _FILENAME.fullmatch(filename):
        raise HTTPException(status_code=422, detail=_NAME_OF_A_FILE)
    return filename.removesuffix(".py")


@router.post("/strategies/upload", summary="保存一个写好的策略文件")
async def upload_strategy(req: StrategyUploadModel):
    """The text under a file name of one's own; a file of that name gets a new version. Prefer POST /strategies/files."""
    def upload():
        library = _library()
        if not library.code_allowed():
            raise library.NotAllowed(library.code_switch()["reason"])
        file, body = _file_of(req.filename), _source({"kind": "code", "code": req.code})
        classes = _classes(req.code)
        try:
            library.open_library().put(file, body)
        except library.Refused as exc:
            raise _Refusal(400, {"detail": exc.args[0], "problem": exc.problem, "errors": []}) from None
        ids = [f"custom:{file}"] if len(classes) == 1 else [f"custom:{file}:{name}" for name in classes]
        return {"filename": f"{file}.py", "strategy_classes": classes, "strategy_id": ids[0], "strategy_ids": ids}
    return await _answer(upload)


@router.delete("/strategies/custom/{filename}", summary="删除自己的策略文件")
async def delete_custom_strategy(filename: str):
    def delete():
        library = _library()
        if not library.code_allowed():
            raise library.NotAllowed(library.code_switch()["reason"])
        file = _file_of(filename)
        library.open_library().delete(f"custom:{file}")
        return {"deleted": f"{file}.py"}
    return await _answer(delete)
