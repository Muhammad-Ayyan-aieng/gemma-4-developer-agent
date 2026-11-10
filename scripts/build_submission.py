"""Validate submission/ against the competition rules and package submission.zip.

Usage (from the repository root):
    python scripts/build_submission.py              # check, then write dist/submission.zip
    python scripts/build_submission.py --check-only # check only

The checks mirror what HARNESS_README.md and the competition Overview state:
allowed file types, no symlinks or path traversal, file-relative !include,
a single allowed base model, only harness tools, generation limits, adapters,
skills, and the 3 GiB size cap. Passing these checks does not guarantee the
harness accepts the submission, but it catches the mistakes we know about.
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
SUBMISSION = REPO / "submission"
OUTPUT = REPO / "dist" / "submission.zip"

ROOT_CONFIG_NAMES = ("agent.yaml", "agent.yml", "root_agent.yaml", "root_agent.yml")
ALLOWED_EXTENSIONS = {".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}
ALLOWED_MODELS = {
    "gemma-4-31b-it-qat-w4a16-ct",
    "gemma-4-12b-it-qat-w4a16-ct",
    "gemma-4-e4b-it-qat-w4a16-ct",
    "gemma-4-e2b-it-qat-w4a16-ct",
}
MODEL_PREFIXES = ("openai/", "google/", "hosted_vllm/", "custom/")
ALLOWED_TOOLS = {
    "run_command", "submit_patch", "get_status", "read_file", "edit_file",
    "write_file", "get_code_neighbors", "search_similar_code", "get_code_subgraph",
}
AGENT_CLASSES = {"LlmAgent", "SequentialAgent", "ParallelAgent", "LoopAgent"}
LLM_AGENT_FIELDS = {
    "agent_class", "name", "model", "adapter", "description", "instruction",
    "global_instruction", "tools", "skills", "sub_agents", "output_key",
    "include_contents", "disallow_transfer_to_parent", "disallow_transfer_to_peers",
    "generate_content_config",
}
WORKFLOW_AGENT_FIELDS = {"agent_class", "name", "description", "sub_agents", "max_iterations"}
GENERATION_FIELDS = {
    "temperature", "top_p", "top_k", "max_output_tokens", "presence_penalty",
    "frequency_penalty", "stop_sequences", "response_mime_type", "seed", "thinking_config",
}
THINKING_FIELDS = {"thinking_budget", "thinking_level", "include_thoughts"}
EVAL_FIELDS = {"timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns"}
STATE_KEYS_ALWAYS = {"problem_description"}  # 'hints' exists only when non-empty
MAX_TOKENS = 32_768
MAX_TOTAL_BYTES = 3 * 1024**3
MAX_INCLUDE_DEPTH = 10
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(\?)?\}")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def rel(path: Path) -> str:
    return path.relative_to(SUBMISSION).as_posix()


# --------------------------------------------------------------------------- files

def collect_files(report: Report) -> list[Path]:
    """Return the non-empty files to package; flag forbidden ones."""
    files: list[Path] = []
    total = 0
    for path in sorted(SUBMISSION.rglob("*")):
        if path.is_symlink():
            report.error(f"{rel(path)}: symlinks are not allowed")
            continue
        if path.is_dir():
            continue
        if path.suffix.lower() not in ALLOWED_EXTENSIONS:
            report.error(f"{rel(path)}: file type '{path.suffix or '(none)'}' is not allowed")
            continue
        size = path.stat().st_size
        if size == 0:
            report.warn(f"{rel(path)}: empty file, left out of the zip")
            continue
        total += size
        files.append(path)
    if total >= MAX_TOTAL_BYTES:
        report.error(f"total size {total:,} bytes is over the 3 GiB limit")
    return files


# --------------------------------------------------------------------------- yaml

def check_relative_path(raw: str, where: str, report: Report) -> bool:
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        report.error(f"{where}: invalid path {raw!r}")
        return False
    if raw.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", raw):
        report.error(f"{where}: absolute path {raw!r} is not allowed")
        return False
    if ".." in re.split(r"[\\/]", raw):
        report.error(f"{where}: '..' in {raw!r} is not allowed (path traversal)")
        return False
    return True


def load_yaml(path: Path, report: Report, stack: tuple[Path, ...] = ()) -> object:
    """Load YAML, resolving !include relative to the including file's folder."""
    if path in stack:
        report.error(f"{rel(path)}: !include cycle")
        return None
    if len(stack) > MAX_INCLUDE_DEPTH:
        report.error(f"{rel(path)}: !include depth over {MAX_INCLUDE_DEPTH}")
        return None

    class Loader(yaml.SafeLoader):
        pass

    def include(loader: yaml.SafeLoader, node: yaml.Node) -> object:
        raw = loader.construct_scalar(node)
        where = f"{rel(path)} (!include {raw})"
        if not check_relative_path(raw, where, report):
            return None
        target = (path.parent / raw).resolve()
        if SUBMISSION.resolve() not in target.parents:
            report.error(f"{where}: resolves outside submission/")
            return None
        if not target.is_file():
            report.error(f"{where}: file not found ({target.relative_to(REPO).as_posix()})")
            return None
        if target.stat().st_size == 0:
            report.error(f"{where}: included file is empty")
        if target.suffix in (".md", ".txt"):
            return target.read_text(encoding="utf-8")
        if target.suffix in (".yaml", ".yml"):
            return load_yaml(target, report, stack + (path,))
        report.error(f"{where}: can only include .md, .txt, .yaml or .yml")
        return None

    Loader.add_constructor("!include", include)
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=Loader)  # noqa: S506
    except yaml.YAMLError as exc:
        report.error(f"{rel(path)}: YAML error: {exc}")
        return None


# --------------------------------------------------------------------------- agents

def check_generation(cfg: object, where: str, report: Report) -> None:
    if cfg is None:
        return
    if not isinstance(cfg, dict):
        report.error(f"{where}: generate_content_config must be a mapping")
        return
    for key in cfg.keys() - GENERATION_FIELDS:
        report.error(f"{where}: generate_content_config.{key} is not allowed")
    mot = cfg.get("max_output_tokens")
    if mot is not None and not (1 <= mot <= MAX_TOKENS):
        report.error(f"{where}: max_output_tokens must be 1..{MAX_TOKENS}")
    if (t := cfg.get("temperature")) is not None and t < 0:
        report.error(f"{where}: temperature must be >= 0")
    if (p := cfg.get("top_p")) is not None and not (0 <= p <= 1):
        report.error(f"{where}: top_p must be within 0..1")
    if (k := cfg.get("top_k")) is not None and k < 1:
        report.error(f"{where}: top_k must be >= 1")
    thinking = cfg.get("thinking_config")
    if isinstance(thinking, dict):
        for key in thinking.keys() - THINKING_FIELDS:
            report.error(f"{where}: thinking_config.{key} is not allowed")
        tb = thinking.get("thinking_budget")
        if tb is not None and not (0 <= tb <= MAX_TOKENS):
            report.error(f"{where}: thinking_budget must be 0..{MAX_TOKENS}")
        if "thinking_level" in thinking:
            report.warn(f"{where}: README advises thinking_budget instead of thinking_level on vLLM")


def check_instruction(text: object, where: str, output_keys: set[str], report: Report) -> None:
    if text is None:
        return
    if not isinstance(text, str):
        report.error(f"{where}: instruction must be text")
        return
    for name, optional in PLACEHOLDER.findall(text):
        if optional or name in STATE_KEYS_ALWAYS or name in output_keys:
            continue
        report.error(
            f"{where}: placeholder {{{name}}} may be missing from session state; "
            f"use {{{name}?}} or remove the braces"
        )


def check_agent(cfg: object, source: Path, ctx: dict, report: Report) -> None:
    where = rel(source)
    if not isinstance(cfg, dict):
        report.error(f"{where}: agent config must be a mapping")
        return
    if source in ctx["visited"]:
        return
    ctx["visited"].add(source)

    agent_class = cfg.get("agent_class", "LlmAgent")
    if agent_class not in AGENT_CLASSES:
        report.error(f"{where}: unknown agent_class {agent_class!r}")
        return
    allowed = LLM_AGENT_FIELDS if agent_class == "LlmAgent" else WORKFLOW_AGENT_FIELDS
    for key in cfg.keys() - allowed:
        report.error(f"{where}: field '{key}' is not supported for {agent_class}")
    if not cfg.get("name"):
        report.error(f"{where}: 'name' is required")
    elif cfg["name"] in ctx["names"]:
        report.error(f"{where}: agent name {cfg['name']!r} is used twice")
    else:
        ctx["names"].add(cfg["name"])

    if agent_class == "LoopAgent":
        mi = cfg.get("max_iterations", 500)
        if not (1 <= mi <= 500):
            report.error(f"{where}: max_iterations must be 1..500")

    if agent_class == "LlmAgent":
        model = cfg.get("model")
        if not model:
            report.error(f"{where}: 'model' is required")
        else:
            for prefix in MODEL_PREFIXES:
                if model.startswith(prefix):
                    model = model[len(prefix):]
            ctx["models"].add(model)

        if adapter := cfg.get("adapter"):
            folder = SUBMISSION / "adapters" / adapter
            for needed in ("adapter_config.json", "adapter_model.safetensors"):
                if not (folder / needed).is_file():
                    report.error(f"{where}: adapter '{adapter}' is missing adapters/{adapter}/{needed}")

        if cfg.get("output_key"):
            ctx["output_keys"].add(cfg["output_key"])
        check_instruction(cfg.get("instruction"), where, ctx["output_keys"], report)
        check_instruction(cfg.get("global_instruction"), where, ctx["output_keys"], report)
        check_generation(cfg.get("generate_content_config"), where, report)

        for skill in cfg.get("skills") or []:
            if not check_relative_path(skill, f"{where} (skill)", report):
                continue
            manifest = SUBMISSION / skill / "SKILL.md"
            if not manifest.is_file():
                report.error(f"{where}: skill '{skill}' has no SKILL.md")
                continue
            head = manifest.read_text(encoding="utf-8")
            match = re.match(r"^---\s*\n(.*?)\n---", head, re.S)
            front = yaml.safe_load(match.group(1)) if match else None
            if not isinstance(front, dict) or not front.get("name"):
                report.error(f"{where}: skill '{skill}' SKILL.md needs YAML frontmatter with 'name'")

        for tool in cfg.get("tools") or []:
            if isinstance(tool, str):
                if tool not in ALLOWED_TOOLS:
                    report.error(f"{where}: tool '{tool}' is not a harness tool")
            elif isinstance(tool, dict) and "agent_tool" in tool:
                follow_config(tool["agent_tool"], where, ctx, report)
            elif isinstance(tool, dict):
                check_agent(tool, source, {**ctx, "visited": set()}, report)
            else:
                report.error(f"{where}: unrecognised tool entry {tool!r}")

    for sub in cfg.get("sub_agents") or []:
        follow_config(sub, where, ctx, report)


def follow_config(ref: object, where: str, ctx: dict, report: Report) -> None:
    if not isinstance(ref, dict) or "config_path" not in ref:
        report.error(f"{where}: expected a mapping with 'config_path', got {ref!r}")
        return
    raw = ref["config_path"]
    if not check_relative_path(raw, f"{where} (config_path)", report):
        return
    target = SUBMISSION / raw  # config_path is relative to the submission root
    if not target.is_file():
        report.error(f"{where}: config_path {raw!r} not found")
        return
    ctx["referenced"].add(target.resolve())
    check_agent(load_yaml(target, report), target, ctx, report)


# --------------------------------------------------------------------------- other

def check_eval_config(report: Report) -> None:
    path = SUBMISSION / "eval_config.yaml"
    if not path.exists():
        return
    data = load_yaml(path, report)
    section = data.get("evaluation") if isinstance(data, dict) else None
    if not isinstance(section, dict):
        report.error("eval_config.yaml: needs an 'evaluation:' mapping")
        return
    for key in section.keys() - EVAL_FIELDS:
        report.error(f"eval_config.yaml: unknown key evaluation.{key}")
    for key, value in section.items():
        if not isinstance(value, (int, float)) or value <= 0:
            report.error(f"eval_config.yaml: evaluation.{key} must be a positive number")


def check_sampling_copies(report: Report) -> None:
    copies = [SUBMISSION / "configs" / "sampling.yaml",
              SUBMISSION / "sub_agents" / "configs" / "sampling.yaml"]
    if all(p.exists() for p in copies):
        a, b = (yaml.safe_load(p.read_text(encoding="utf-8")) for p in copies)
        if a != b:
            report.warn("configs/sampling.yaml and sub_agents/configs/sampling.yaml differ")


def validate() -> tuple[Report, list[Path]]:
    report = Report()
    if not SUBMISSION.is_dir():
        report.error("submission/ folder not found")
        return report, []

    files = collect_files(report)

    roots = [SUBMISSION / n for n in ROOT_CONFIG_NAMES if (SUBMISSION / n).is_file()]
    if len(roots) != 1:
        report.error(f"need exactly one root config, found {len(roots)}")
        return report, files

    ctx = {"models": set(), "names": set(), "output_keys": set(),
           "visited": set(), "referenced": set()}
    check_agent(load_yaml(roots[0], report), roots[0], ctx, report)

    if len(ctx["models"]) != 1:
        report.error(f"all agents must use one model, found {sorted(ctx['models'])}")
    for model in ctx["models"] - ALLOWED_MODELS:
        report.error(f"model {model!r} is not allowed in competition submissions")

    for path in SUBMISSION.joinpath("sub_agents").glob("*.y*ml"):
        if path.resolve() not in ctx["referenced"]:
            report.warn(f"{rel(path)}: agent config is not referenced from agent.yaml")

    check_eval_config(report)
    check_sampling_copies(report)
    return report, files


def build_zip(files: list[Path]) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, arcname=rel(path))


def main() -> int:
    global SUBMISSION, OUTPUT
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check-only", action="store_true", help="validate without writing the zip")
    parser.add_argument("--source", type=Path, default=SUBMISSION,
                        help="submission folder to validate and zip (default: submission/)")
    parser.add_argument("--out", type=Path, default=OUTPUT,
                        help="zip file to write (default: dist/submission.zip)")
    args = parser.parse_args()
    SUBMISSION = args.source.resolve()
    OUTPUT = args.out.resolve()

    report, files = validate()
    for msg in report.warnings:
        print(f"WARNING  {msg}")
    for msg in report.errors:
        print(f"ERROR    {msg}")
    if report.errors:
        print(f"\nFAILED: {len(report.errors)} error(s). No zip written.")
        return 1

    print(f"\nOK: {len(files)} file(s) passed all checks.")
    if args.check_only:
        return 0
    build_zip(files)
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes):")
    for path in files:
        print(f"  {rel(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
