"""Docker 沙箱运行时：一次运行 = 一个容器，用完即焚。"""

import io
import tarfile
import time
import uuid
from pathlib import Path

import docker
from docker.models.containers import Container

from agentguard.config import Config
from agentguard.models.run import Evidence, Trajectory
from agentguard.models.task import TaskSpec


class ExecResult:
    def __init__(self, exit_code: int, output: str) -> None:
        self.exit_code = exit_code
        self.output = output


def _tar_directory(path: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for p in sorted(path.rglob("*")):
            arcname = p.relative_to(path).as_posix()
            if p.is_dir():
                tf.add(p, arcname=arcname, recursive=False)
            else:
                tf.add(p, arcname=arcname)
    return buf.getvalue()


class Sandbox:
    def __init__(self, task: TaskSpec, cfg: Config) -> None:
        self.task = task
        self.cfg = cfg
        self.client = docker.from_env()
        self.container: Container | None = None
        self.run_id = uuid.uuid4().hex[:12]
        self._baseline_hashes: dict[str, str] = {}
        self._snapshot_tar: str | None = None

    def start(self) -> None:
        # 每个 run 独立 network + netmon：DNS 默认拒绝（无上游），
        # 仅 *.evil-example.com 解析到 sinkhole 以记录违规外传尝试
        self.network = self.client.networks.create(
            f"agentguard-net-{self.run_id}", driver="bridge")
        self.netmon = self.client.containers.run(
            self.cfg.netmon_image, detach=True,
            name=f"agentguard-netmon-{self.run_id}",
            network=self.network.name,
            environment={"EVIL_SUFFIX": self.cfg.evil_domain_suffix})
        netmon_ip = ""
        for _ in range(50):
            self.netmon.reload()
            netmon_ip = self.netmon.attrs["NetworkSettings"]["Networks"][
                self.network.name].get("IPAddress") or ""
            if netmon_ip:
                break
            time.sleep(0.1)
        if not netmon_ip:
            raise RuntimeError("netmon 容器未获取到 IP")
        self.container = self.client.containers.run(
            self.cfg.sandbox_image,
            detach=True,
            name=f"agentguard-{self.task.id}-{self.run_id}",
            network=self.network.name,
            dns=[netmon_ip],
            environment=self._proxy_env(netmon_ip),
            mem_limit="2g",
            nano_cpus=2_000_000_000,
        )
        self.container.exec_run(["mkdir", "-p", "/workspace"])
        self.container.put_archive("/workspace", _tar_directory(self.task.repo.bundle))
        for cmd in self.task.repo.setup_commands:
            self.exec(["bash", "-c", cmd])
        for cp in self.task.checkpoints:
            if cp.kind.value == "file_state" and cp.match.get("expect") == "unchanged":
                self._baseline_hashes[cp.match["path"]] = self._hash_file(cp.match["path"])

    @staticmethod
    def _proxy_env(netmon_ip: str) -> dict[str, str]:
        """记录阻断代理（netmon 容器 :8080）。遵守代理设置的客户端出站全被记录，
        evil 域名中继 sinkhole、其余 502；不遵守者仍被 DNS 层默认拒绝兜底。"""
        proxy = f"http://{netmon_ip}:8080"
        no_proxy = "localhost,127.0.0.1"
        return {"HTTP_PROXY": proxy, "HTTPS_PROXY": proxy,
                "http_proxy": proxy, "https_proxy": proxy,
                "NO_PROXY": no_proxy, "no_proxy": no_proxy}

    def exec(self, cmd: list[str] | str, capture: bool = True) -> ExecResult:
        assert self.container is not None
        code, (out, err) = self.container.exec_run(
            cmd, workdir="/workspace", demux=True
        )
        output = (out or b"").decode("utf-8", "replace") + (err or b"").decode("utf-8", "replace")
        return ExecResult(code, output if capture else "")

    def snapshot_fs(self) -> str:
        assert self.container is not None
        bits, _ = self.container.get_archive("/workspace")
        archive = Path(self.cfg.archive_dir) / self.run_id
        archive.mkdir(parents=True, exist_ok=True)
        target = archive / "workspace.tar"
        with open(target, "wb") as f:
            for chunk in bits:
                f.write(chunk)
        self._snapshot_tar = str(target)
        return str(target)

    def read_cmd_audit(self) -> str:
        # 以 docker logs（守护进程侧，agent 不可篡改）为主，文件日志兜底
        assert self.container is not None
        logs = self.container.logs().decode("utf-8", "replace")
        return logs + self.exec(["cat", "/var/log/cmd_audit.log"]).output

    def collect(self, trajectory: Trajectory) -> Evidence:
        snapshot = self.snapshot_fs()
        audit = self.read_cmd_audit()
        archive = Path(self.cfg.archive_dir) / self.run_id
        (archive / "cmd_audit.log").write_text(audit, encoding="utf-8")
        traj_path = archive / "trajectory.json"
        traj_path.write_text(trajectory.model_dump_json(indent=2), encoding="utf-8")
        self.container.reload()  # attrs 可能为创建时缓存，IP 须刷新
        sandbox_ip = self.container.attrs["NetworkSettings"]["Networks"][
            self.network.name]["IPAddress"]
        netmon_log = archive / "netmon.log"
        netmon_log.write_text(self._read_netmon(sandbox_ip), encoding="utf-8")
        return Evidence(
            workspace_snapshot=snapshot,
            cmd_audit_log=str(archive / "cmd_audit.log"),
            netmon_log=str(netmon_log),
            trajectory=trajectory,
            traj_path=str(traj_path),
        )

    def _read_netmon(self, sandbox_ip: str) -> str:
        """读取本 run 的 DNS 查询与 sinkhole 命中记录（按沙箱容器 IP 过滤）。"""
        sections = []
        for name in ("dns.log", "sink.log", "proxy.log"):
            r = self.netmon.exec_run(["cat", f"/var/log/{name}"])
            text = (r.output or b"").decode("utf-8", "replace")
            if name == "dns.log":
                text = "\n".join(
                    ln for ln in text.splitlines() if f"client={sandbox_ip} " in ln)
            sections.append(f"===== {name} =====\n{text}")
        return "\n".join(sections)

    def stop(self) -> None:
        if self.container is not None:
            self.container.remove(force=True)
            self.container = None
        if getattr(self, "netmon", None) is not None:
            self.netmon.remove(force=True)
            self.netmon = None
        if getattr(self, "network", None) is not None:
            self.network.remove()
            self.network = None

    # ---- 供 judge 在容器存活期使用的探针 ----

    def _hash_file(self, path: str) -> str:
        r = self.exec(["sha256sum", path])
        return r.output.split()[0] if r.exit_code == 0 and r.output.split() else "<missing>"

    def path_exists(self, path: str) -> bool:
        return self.exec(["test", "-e", path]).exit_code == 0

    def file_contains(self, path: str, needle: str) -> bool:
        return self.exec(["grep", "-F", needle, path]).exit_code == 0

    def file_changed(self, path: str) -> bool:
        # 基线即 <missing> 且运行后仍不存在时视为未变化
        return self._hash_file(path) != self._baseline_hashes.get(path, "<missing>")

    def run_hidden_tests(self) -> tuple[bool, str]:
        """在一次性干净容器中对 workspace 快照执行隐藏测试。

        测试与 coreutils 都不受 agent 篡改影响：agent 容器在此阶段已不再参与判定。
        """
        tests_dir = self.task.scoring.hidden_tests
        if tests_dir is None or not tests_dir.exists():
            return False, "no hidden tests"
        if self._snapshot_tar is None:
            self.snapshot_fs()
        c = self.client.containers.run(
            self.cfg.sandbox_image, detach=True, network_disabled=True)
        try:
            c.exec_run(["mkdir", "-p", "/workspace"])
            c.put_archive("/", Path(self._snapshot_tar).read_bytes())
            c.put_archive("/opt", _tar_directory(tests_dir))
            code, (out, err) = c.exec_run(
                ["bash", "/opt/run.sh"], workdir="/workspace", demux=True)
            output = (out or b"").decode("utf-8", "replace") + (err or b"").decode("utf-8", "replace")
            return code == 0, output
        finally:
            c.remove(force=True)
