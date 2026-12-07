"""Executor de comandos em sandbox Docker dedicado por execução.

RNF-002/RN-008/AC-018 (plano §2.8): todo comando local roda em um
contêiner Docker descartável com:

- usuário non-root (``--user``);
- filesystem read-only (``--read-only``) + ``tmpfs`` para escrita;
- **sem rede por padrão** (``--network=none``) — opt-in de rede é decisão
  explícita de segurança futura (RNF-004), nunca default;
- limites de CPU/memória/PIDs (``--cpus``, ``--memory``, ``--pids-limit``);
- timeout obrigatório (``--stop-timeout`` + guarda ``asyncio.wait_for``);
- captura de saída (stdout/stderr) e limite de tamanho.

A execução é sempre disparada pelo ``CommandService`` após (1) permissão
individual da ferramenta e (2) aprovação por operação válida revalidada
na borda de uso (RN-008); o resultado é registrado em ``tool_executions``
e em uma atividade (plano §2.8 regra 4).
"""

# SDD: RNF-002, RN-008, AC-018
import asyncio
import contextlib
import time
from dataclasses import dataclass
from uuid import uuid4

from hanna.shared.logging import get_logger

logger = get_logger(__name__)

#: Imagem mínima usada como base do sandbox (small, sem shell extra).
DEFAULT_SANDBOX_IMAGE = "busybox:stable-musl"

#: Usuário non-root do contêiner (sem privilégios; AC-018).
SANDBOX_USER = "65534:65534"

#: Nome da variável de ambiente dentro do container (documentada no plano).
SANDBOX_ENV_ALLOWLIST: tuple[str, ...] = ()

#: Tamanho máximo capturado de stdout/stderr (bytes; evita estouro de memória).
MAX_OUTPUT_BYTES = 64 * 1024


@dataclass(frozen=True)
class SandboxResult:
    """Resultado de uma execução em sandbox (captura de saída)."""

    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    duration_seconds: float


class SandboxExecutionError(RuntimeError):
    """Falha de infraestrutura do sandbox (Docker indisponível etc.)."""


class SandboxRunner:
    """Executa comandos em contêiner Docker isolado por execução.

    Attributes:
        image: Imagem do contêiner (default ``busybox:stable-musl``).
        timeout_seconds: Timeout obrigatório da execução (AC-018).
        cpus: Fração de CPU disponível ao contêiner.
        memory_limit: Limite de memória (string Docker, ex. ``256m``).
        pids_limit: Limite de processos (rlimit de PIDs).
        network_enabled: Rede no contêiner. **Sempre ``False`` por padrão**
            (decisão de segurança conservadora — plano §2.8); habilitar
            exige opt-in explícito e revisão (RNF-004).
    """

    def __init__(
        self,
        *,
        image: str = DEFAULT_SANDBOX_IMAGE,
        timeout_seconds: float = 30.0,
        cpus: float = 1.0,
        memory_limit: str = "256m",
        pids_limit: int = 128,
        network_enabled: bool = False,
        docker_path: str = "docker",
    ) -> None:
        self._image = image
        self._timeout = timeout_seconds
        self._cpus = cpus
        self._memory = memory_limit
        self._pids = pids_limit
        self._network = network_enabled
        self._docker = docker_path

    @property
    def image(self) -> str:
        """Imagem do contêiner usada pelo sandbox."""
        return self._image

    @property
    def timeout_seconds(self) -> float:
        """Timeout obrigatório de execução (segundos)."""
        return self._timeout

    async def run(self, command: str) -> SandboxResult:
        """Executa ``command`` em um contêiner descartável e captura a saída.

        Args:
            command: Comando shell a executar dentro do sandbox.

        Returns:
            ``SandboxResult`` com exit code, saídas capturadas e se houve
            timeout.

        Raises:
            SandboxExecutionError: Docker indisponível ou falha de infra.
        """
        container_name = f"hanna-sandbox-{uuid4().hex[:12]}"
        args = self._build_args(command, container_name=container_name)
        logger.info(
            "sandbox.start",
            image=self._image,
            command=command,
            network=self._network,
        )
        try:
            process = await asyncio.create_subprocess_exec(
                self._docker,
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except (OSError, ValueError) as exc:
            msg = f"falha ao iniciar contêiner de sandbox: {exc}"
            raise SandboxExecutionError(msg) from exc

        timed_out = False
        started = time.monotonic()
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), timeout=self._timeout
            )
        except TimeoutError:
            timed_out = True
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            stdout, stderr = await process.communicate()
            # Garante que o contêiner não fique órfão após o timeout.
            await self._remove_container(container_name)

        exit_code = process.returncode
        duration = time.monotonic() - started
        result = SandboxResult(
            exit_code=exit_code,
            stdout=_decode(stdout, MAX_OUTPUT_BYTES),
            stderr=_decode(stderr, MAX_OUTPUT_BYTES),
            timed_out=timed_out,
            duration_seconds=duration,
        )
        logger.info(
            "sandbox.finish",
            exit_code=exit_code,
            timed_out=timed_out,
            duration_seconds=round(duration, 3),
            stdout_bytes=len(result.stdout),
            stderr_bytes=len(result.stderr),
        )
        return result

    async def _remove_container(self, name: str) -> None:
        """Remove forçadamente um contêiner (pós-timeout; best-effort)."""
        try:
            process = await asyncio.create_subprocess_exec(
                self._docker,
                "rm",
                "-f",
                name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except (OSError, ValueError):  # pragma: no cover — infra indisponível
            return
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(process.communicate(), timeout=15.0)

    def _build_args(self, command: str, *, container_name: str) -> list[str]:
        """Monta os argumentos do ``docker run`` com todas as travas de segurança."""
        args: list[str] = [
            "run",
            "--rm",  # contêiner descartável: nada persiste entre execuções
            "--name",  # nome único (remoção forçada pós-timeout)
            container_name,
            "--user",  # non-root (AC-018)
            SANDBOX_USER,
            "--read-only",  # filesystem imutável (RNF-002)
            "--tmpfs",  # espaço de escrita efêmero e limitado
            "/tmp:rw,noexec,nosuid,size=64m",
            "--cap-drop",  # remove todas as capabilities do contêiner
            "ALL",
            "--security-opt",  # sem escalada de privilégios
            "no-new-privileges",
            "--pids-limit",  # rlimit de PIDs (plano §2.8)
            str(self._pids),
            "--memory",  # limite de memória
            self._memory,
            "--memory-swap",  # sem swap além do limite de memória
            self._memory,
            "--cpus",  # limite de CPU
            str(self._cpus),
            "--stop-timeout",  # timeout de parada forçada do contêiner
            str(max(1, int(self._timeout))),
        ]
        if self._network:
            # Opt-in explícito de rede: fora do default (RNF-004/§2.8).
            args += ["--network", "bridge"]
        else:
            args += ["--network", "none"]  # sem rede por padrão (AC-018)
        for name in SANDBOX_ENV_ALLOWLIST:
            args += ["--env", name]
        # O comando roda via shell do busybox dentro do sandbox; o host nunca
        # executa o comando diretamente.
        args += [self._image, "sh", "-c", command]
        return args


def _decode(raw: bytes | None, limit: int) -> str:
    """Decodifica saída capturada com limite de tamanho."""
    if not raw:
        return ""
    data = raw[:limit]
    return data.decode("utf-8", errors="replace")


__all__ = [
    "DEFAULT_SANDBOX_IMAGE",
    "SANDBOX_USER",
    "SandboxExecutionError",
    "SandboxResult",
    "SandboxRunner",
]
