#!/usr/bin/env python3
"""Universal Helm chart generator for getting-started-todo-app-fastapi.

Supports generating charts for:
  - local_kind   (compose-local_kind.yaml -> charts/getting-started-todo-app-fastapi.local_kind)
  - github_kind  (compose-prod-GitHub.yml -> charts/getting-started-todo-app-fastapi.github_kind)
  - gcp_gke      (compose-prod-GCPRegistry.yml -> charts/getting-started-todo-app-fastapi.gcp_gke)
  - all          (generates all 3 charts above)

Usage:
  python scripts/generate-chart.py [local_kind | github_kind | gcp_gke | all]
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KATENARY = REPO / "katenary.exe"
PROJECT_DIR_NAME = "getting-started-todo-app-fastapi"
DEFAULT_ICON = "https://raw.githubusercontent.com/cstpeace0191/getting-started-todo-app-fastapi/main/client/public/favicon.ico"

ENV_CONFIGS = {
    "local_kind": {
        # 차트 생성 전용 (katenary 라벨 포함). compose-prod-build.yml 은 docker compose 로컬 실행용
        "compose": REPO / "compose-local_kind.yaml",
        "chart": REPO / "charts" / "getting-started-todo-app-fastapi.local_kind",
    },
    "github_kind": {
        "compose": REPO / "compose-prod-GitHub.yml" if (REPO / "compose-prod-GitHub.yml").is_file() else REPO / "compose-github_kind.yaml",
        "chart": REPO / "charts" / "getting-started-todo-app-fastapi.github_kind",
    },
    "gcp_gke": {
        "compose": REPO / "compose-prod-GCPRegistry.yml" if (REPO / "compose-prod-GCPRegistry.yml").is_file() else REPO / "compose-gcp_gke.yaml",
        "chart": REPO / "charts" / "getting-started-todo-app-fastapi.gcp_gke",
    },
}


# katenary 는 NOTES.txt 의 서비스별 ingress 블록을 실행할 때마다 다른 순서로 쓴다 (Go map 순회).
# 같은 입력이면 같은 차트가 나오도록 서비스 이름 순으로 정렬한다.
_INGRESS_BLOCK = re.compile(
    r"\{\{- if and \.Values\.(\w+)\.ingress .*?\n.*?\n\{\{- end \}\}\n"
)


def normalize_notes(chart_out: Path) -> None:
    notes = chart_out / "templates" / "NOTES.txt"
    if not notes.is_file():
        return
    text = notes.read_text(encoding="utf-8")
    blocks = list(_INGRESS_BLOCK.finditer(text))
    if len(blocks) < 2:
        return
    start, end = blocks[0].start(), blocks[-1].end()
    if text[start:end] != "".join(m.group(0) for m in blocks):
        return  # 블록이 연속되지 않으면 건드리지 않음
    ordered = "".join(m.group(0) for m in sorted(blocks, key=lambda m: m.group(1)))
    notes.write_text(text[:start] + ordered + text[end:], encoding="utf-8", newline="\n")


def generate_single_chart(target: str, app_version: str = "1.0.0", chart_version: str = "0.1.0") -> int:
    config = ENV_CONFIGS.get(target)
    if not config:
        print(f"ERROR: Unknown target '{target}'. Valid targets: {list(ENV_CONFIGS.keys())}", file=sys.stderr)
        return 1

    source_compose = config["compose"]
    chart_out = config["chart"]

    if not source_compose.is_file():
        print(f"ERROR: Compose file '{source_compose}' not found", file=sys.stderr)
        return 1

    katenary_bin = str(KATENARY) if KATENARY.is_file() else "katenary"

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / PROJECT_DIR_NAME
        project.mkdir()
        shutil.copyfile(source_compose, project / "compose.yaml")

        cmd = [
            katenary_bin, "convert",
            "-o", str(chart_out),
            "-a", app_version,
            "-v", chart_version,
            "-i", DEFAULT_ICON,
            "-f",
        ]
        result = subprocess.run(cmd, cwd=project)
        if result.returncode != 0:
            return result.returncode

    normalize_notes(chart_out)

    # Apply backend service type patch
    patch = REPO / "scripts" / "patch-service-type.py"
    if patch.is_file():
        ret = subprocess.run([sys.executable, str(patch), str(chart_out)], cwd=REPO).returncode
        if ret != 0:
            return ret

    # Synchronize production manifests and templates
    sync_script = REPO / "scripts" / "sync_charts.py"
    if sync_script.is_file():
        ret = subprocess.run([sys.executable, str(sync_script)], cwd=REPO).returncode
        if ret != 0:
            return ret

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Helm charts with Katenary")
    parser.add_argument("target", nargs="?", default="all",
                        choices=["local_kind", "github_kind", "gcp_gke", "all"],
                        help="Target environment (default: all)")
    parser.add_argument("-a", "--app-version", default="1.0.0", help="Application version")
    parser.add_argument("-v", "--chart-version", default="0.1.0", help="Chart version")

    args = parser.parse_args()

    targets = list(ENV_CONFIGS.keys()) if args.target == "all" else [args.target]

    for t in targets:
        print(f"\n==========================================")
        print(f" Generating Helm chart: {t}")
        print(f"==========================================")
        code = generate_single_chart(t, args.app_version, args.chart_version)
        if code != 0:
            print(f"FAILED to generate chart for {t}", file=sys.stderr)
            return code

    print("\n[SUCCESS] All requested charts generated and patched successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

