"""Acesso remoto: senha (hash scrypt), sessões assinadas e limite de tentativas.

Também protege o acesso local contra sites maliciosos abertos no navegador:
- só aceita cabeçalho ``Host`` de endereços conhecidos (evita *DNS rebinding*);
- WebSockets só são aceitos da mesma origem (``Origin`` igual ao ``Host``).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import os
import secrets
import socket
import threading
import time
from pathlib import Path

from .erros import ErroSDR

NOME_COOKIE = "sdrstudio_sessao"
DURACAO_SESSAO_S = 30 * 24 * 3600
MAX_FALHAS = 5
JANELA_FALHAS_S = 60.0
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


def gerar_hash_senha(senha: str) -> str:
    if len(senha) < 8:
        raise ErroSDR("SENHA_FRACA")
    sal = os.urandom(16)
    chave = hashlib.scrypt(
        senha.encode("utf-8"), salt=sal, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${base64.b64encode(sal).decode()}${base64.b64encode(chave).decode()}"


def verificar_senha(senha: str, hash_armazenado: str | None) -> bool:
    if not hash_armazenado:
        return False
    try:
        _, n, r, p, sal_b64, chave_b64 = hash_armazenado.split("$")
        sal = base64.b64decode(sal_b64)
        esperado = base64.b64decode(chave_b64)
        obtido = hashlib.scrypt(
            senha.encode("utf-8"), salt=sal, n=int(n), r=int(r), p=int(p), dklen=len(esperado)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(obtido, esperado)


class Seguranca:
    def __init__(self, arquivo_segredo: Path | None) -> None:
        self._segredo = self._carregar_segredo(arquivo_segredo)
        self._falhas: dict[str, list[float]] = {}
        self._trava = threading.Lock()

    @staticmethod
    def _carregar_segredo(arquivo: Path | None) -> bytes:
        if arquivo is None:
            return secrets.token_bytes(32)
        if arquivo.exists():
            dados = arquivo.read_bytes()
            if len(dados) >= 32:
                return dados[:32]
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        dados = secrets.token_bytes(32)
        arquivo.write_bytes(dados)
        try:
            os.chmod(arquivo, 0o600)
        except OSError:
            pass
        return dados

    # ---------------------------------------------------------------- sessões
    def criar_sessao(self, hash_senha: str) -> str:
        expira = int(time.time()) + DURACAO_SESSAO_S
        aleatorio = secrets.token_urlsafe(12)
        corpo = f"{expira}.{aleatorio}"
        return f"{corpo}.{self._assinar(corpo, hash_senha)}"

    def sessao_valida(self, token: str | None, hash_senha: str | None) -> bool:
        if not token or not hash_senha:
            return False
        try:
            expira_txt, aleatorio, assinatura = token.split(".")
            expira = int(expira_txt)
        except ValueError:
            return False
        if expira < time.time():
            return False
        esperado = self._assinar(f"{expira_txt}.{aleatorio}", hash_senha)
        return hmac.compare_digest(assinatura, esperado)

    def _assinar(self, corpo: str, hash_senha: str) -> str:
        # Incluir o hash da senha faz todas as sessões caírem quando a senha muda.
        mac = hmac.new(self._segredo, f"{corpo}|{hash_senha}".encode(), hashlib.sha256)
        return base64.urlsafe_b64encode(mac.digest()).decode().rstrip("=")

    # ---------------------------------------------------------------- tentativas
    def verificar_bloqueio(self, ip: str) -> None:
        agora = time.monotonic()
        with self._trava:
            falhas = [t for t in self._falhas.get(ip, []) if agora - t < JANELA_FALHAS_S]
            self._falhas[ip] = falhas
            if len(falhas) >= MAX_FALHAS:
                restante = int(JANELA_FALHAS_S - (agora - falhas[0])) + 1
                raise ErroSDR("MUITAS_TENTATIVAS", segundos=restante)

    def registrar_falha(self, ip: str) -> None:
        with self._trava:
            self._falhas.setdefault(ip, []).append(time.monotonic())

    def limpar_falhas(self, ip: str) -> None:
        with self._trava:
            self._falhas.pop(ip, None)


# -------------------------------------------------------------------- endereços
def eh_local(ip: str | None) -> bool:
    if not ip:
        return False
    if ip == "testclient":  # cliente de testes do Starlette
        return True
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def host_sem_porta(host: str) -> str:
    host = host.strip().lower()
    if host.startswith("["):
        return host[1 : host.find("]")] if "]" in host else host
    if host.count(":") == 1:
        return host.split(":", 1)[0]
    return host


def host_permitido(host_cabecalho: str | None, remoto_ativo: bool) -> bool:
    """Aceita localhost/loopback; com acesso remoto, também IPs e o nome deste computador."""
    if not host_cabecalho:
        return False
    host = host_sem_porta(host_cabecalho)
    if host in ("localhost", "testserver"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if not remoto_ativo:
            return False
        nome = socket.gethostname().lower()
        return host in (nome, f"{nome}.local", f"{nome}.lan")
    return ip.is_loopback or remoto_ativo


def enderecos_rede_local() -> list[str]:
    """IPs desta máquina na rede local (para mostrar o endereço de acesso pelo celular)."""
    ips: set[str] = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 9))  # endereço de documentação; nada é enviado
            ips.add(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(str(info[4][0]))
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))
